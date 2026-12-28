"""Job discovery from configured employer boards (Greenhouse/Lever), optional web search and user-provided sources.

Nothing is invented: if no source is configured, the result says so. Search hits are leads, not verified jobs.
"""
from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass, field
from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...models import DiscoverySource, Opportunity, User
from ...providers.ats.base import AtsError, JobPosting
from ...providers.search.base import canonical_url
from .. import container
from ..intake.extract import extract_deterministic
from ..opportunities import create_from_extraction, find_duplicate
from ..verification.domain import host_of, registrable, title_match_ratio

log = logging.getLogger(__name__)

NO_PROXY_PORTALS = {"linkedin.com", "indeed.com"}


@dataclass
class Criteria:
    keywords: list[str] = field(default_factory=list)
    skills: list[str] = field(default_factory=list)
    location: str = ""
    work_mode: str = ""
    job_type: str = ""
    experience_level: str = ""
    use_boards: bool = True
    use_search: bool = True
    limit: int = 20
    titles_first: bool = False  # goal-driven agent: read many boards at once by title, then open only the jobs that fit
    junior: bool = False  # leave out titles that ask for seniority
    extra_boards: list[tuple[str, str, str]] = field(default_factory=list)  # (kind, token, label) read for this search only


@dataclass
class DiscoveryResult:
    opportunities: list[Opportunity] = field(default_factory=list)
    new_count: int = 0
    sources: list[dict] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _relevance(p: JobPosting, c: Criteria) -> float:
    if not c.keywords and not c.skills:
        return 1.0
    blob = f"{p.title} {p.team}".lower()
    desc = p.description.lower()
    best = max((title_match_ratio(k, p.title) for k in c.keywords), default=0.0)
    kw_in_desc = any(k.lower() in desc for k in c.keywords)
    skill_hits = sum(1 for s in c.skills if s.lower() in desc or s.lower() in blob)
    return max(best, 0.5 if kw_in_desc else 0.0, min(1.0, skill_hits / max(len(c.skills), 1)) * 0.8 if c.skills else 0.0)


def _loc_ok(p: JobPosting, c: Criteria) -> bool:
    if not c.location:
        return True
    want = c.location.lower()
    have = f"{p.location} {p.workplace}".lower()
    for old, new in (("bangalore", "bengaluru"), ("gurgaon", "gurugram"), ("bombay", "mumbai")):  # one city, two spellings
        want, have = want.replace(old, new), have.replace(old, new)
    return want in have or "remote" in have and c.work_mode == "remote" or not p.location


def posting_to_opportunity(db: Session, user: User, p: JobPosting, company: str, *, source_label: str) -> tuple[Opportunity, bool]:
    canonical = canonical_url(p.url or p.apply_url)
    dup = find_duplicate(db, user, canonical=canonical, external_id=p.external_id, ats_board=p.board)
    if dup:
        return dup, False
    ex = extract_deterministic(f"{p.title}\n{p.description}", source_type=p.provider)
    ex.company_name, ex.role_title, ex.location = company or None, p.title, p.location or ex.location
    ex.application_url = p.apply_url or p.url
    ex.method = f"{p.provider}_api"
    if p.commitment:
        c = p.commitment.lower()
        ex.employment_type = "internship" if "intern" in c else "full-time" if "full" in c else "part-time" if "part" in c else "contract" if "contract" in c else ex.employment_type
    if p.workplace:
        w = p.workplace.lower()
        ex.work_mode = "remote" if "remote" in w else "hybrid" if "hybrid" in w else "onsite" if "on-site" in w or "onsite" in w else ex.work_mode
    # the employer's own domain, if the posting is hosted there
    host = host_of(p.url) if p.url else ""
    if host and not any(h in host for h in ("greenhouse.io", "lever.co")):
        ex.company_domain = registrable(host)
    opp = create_from_extraction(
        db, user, ex, raw_text=p.description, source_url=p.url or p.apply_url, source_type=p.provider,
        ats=p.provider, ats_board=p.board, external_id=p.external_id,
    )
    opp.reviewed = True
    return opp, True


_SENIOR = re.compile(r"\b(senior|sr|staff|principal|lead|manager|director|head|vp|vice president|architect|distinguished|fellow)\b", re.I)
_ARTICLE = re.compile(r"\b(how to|guide|tips|top \d+|best \d+|salary|salaries|interview questions|what is|vs\.?|course|bootcamp|resume (examples|template))\b", re.I)
_INTERN = re.compile(r"\bintern(ship)?s?\b", re.I)


async def _by_title(sources: list, c: Criteria) -> list[tuple[object, list[JobPosting] | None, int, str]]:
    """(source, matching postings, jobs on the board, error) for every board, read in parallel."""

    async def read(s):
        reader = container.ats_reader(s.kind, s.token)
        try:
            jobs = await (reader.list_jobs(content=False) if s.kind == "greenhouse" else reader.list_jobs())
            scored = []
            for j in jobs:
                r = max((title_match_ratio(k, j.title) for k in c.keywords), default=0.0)
                if r >= 0.6 and _loc_ok(j, c) and not (c.junior and _SENIOR.search(j.title)):
                    scored.append((c.job_type == "internship" and bool(_INTERN.search(j.title)), r, j))
            scored.sort(key=lambda x: (-x[0], -x[1]))
            picked = list({j.title.lower(): j for _, _, j in reversed(scored)}.values())[::-1][:3]  # one posting per title
            if s.kind == "greenhouse":
                picked = list(await asyncio.gather(*(reader.get_job(j.external_id) for j in picked)))
            return s, picked, len(jobs), ""
        except AtsError as e:
            return s, None, 0, str(e)

    return list(await asyncio.gather(*(read(s) for s in sources)))


async def discover_jobs(db: Session, user: User, c: Criteria) -> DiscoveryResult:
    res = DiscoveryResult()
    seen: set[str] = set()

    def add(o: Opportunity, new: bool):
        if o.id in seen:
            return
        seen.add(o.id)
        res.opportunities.append(o)
        res.new_count += int(new)

    if c.use_boards:
        sources: list = list(db.scalars(select(DiscoverySource).where(DiscoverySource.user_id == user.id)).all())
        saved = {(s.kind, s.token) for s in sources}
        sources += [SimpleNamespace(kind=k, token=t, label=lab) for k, t, lab in c.extra_boards if (k, t) not in saved]
        if not sources:
            res.notes.append("No employer job boards are saved yet. Add a Greenhouse board token or Lever site name to read an employer's published jobs.")
        if c.titles_first:
            db.commit()  # never hold a write lock across a network call
            for s, picked, total, err in await _by_title(sources, c):
                name = s.label or s.token.replace("-", " ").title()
                if picked is None:
                    res.sources.append({"source": f"{s.kind}:{s.token}", "status": "error", "message": err, "count": 0})
                    continue
                for j in picked:
                    add(*posting_to_opportunity(db, user, j, name, source_label=s.label))
                res.sources.append({"source": f"{s.kind}:{s.token}", "status": "ok", "message": f"Read {total} published job(s); {len(picked)} matched your goal.", "count": len(picked)})
            sources = []
        for s in sources:
            db.commit()  # never hold a write lock across a network call
            reader = container.ats_reader(s.kind, s.token)
            try:
                jobs = await reader.list_jobs()
            except AtsError as e:
                res.sources.append({"source": f"{s.kind}:{s.token}", "status": "error", "message": str(e), "count": 0})
                continue
            company = s.label or ""
            if not company and s.kind == "greenhouse":
                try:
                    company = await reader.board_name()  # type: ignore[attr-defined]
                except AtsError:
                    company = ""
            company = company or s.token.replace("-", " ").title()
            ranked = sorted(((j, _relevance(j, c)) for j in jobs if _loc_ok(j, c)), key=lambda x: -x[1])
            picked = [j for j, r in ranked if r >= 0.5][: c.limit]
            for j in picked:
                o, new = posting_to_opportunity(db, user, j, company, source_label=s.label)
                add(o, new)
            res.sources.append({"source": f"{s.kind}:{s.token}", "status": "ok", "message": f"Read {len(jobs)} published job(s); {len(picked)} matched your criteria.", "count": len(picked)})

    if c.use_search:
        db.commit()
        search = container.get_search(user.id)
        if not search.any_configured:
            res.sources.append({"source": "web search", "status": "not_configured", "message": "No search provider is configured on this server, so broad web search was skipped.", "count": 0})
        else:
            q = " ".join([*(c.keywords[:2] or ["jobs"]), c.job_type, c.location, "apply careers"]).strip()
            out = await search.search(q, limit=min(c.limit, 10))
            if not out.available and not out.results:
                res.sources.append({"source": "web search", "status": "unavailable", "message": out.message, "count": 0})
            else:
                n = 0
                for r in out.results:
                    if _ARTICLE.search(r.title):  # advice pages are not jobs
                        continue
                    h = registrable(host_of(r.url))
                    canon = canonical_url(r.url)
                    dup = find_duplicate(db, user, canonical=canon)
                    if dup:
                        add(dup, False)
                        continue
                    ex = extract_deterministic(f"{r.title}\n{r.snippet}", source_type="search")
                    ex.role_title = ex.role_title or r.title[:120]
                    ex.application_url, ex.method = r.url, f"search:{out.provider}"
                    ex.warnings.append("Found by web search. This is a lead, not a verified listing: open the page and verify it.")
                    o = create_from_extraction(db, user, ex, raw_text=r.snippet, source_url=r.url, source_type="search")
                    add(o, True)
                    n += 1
                res.sources.append({"source": f"web search ({out.provider})", "status": "ok", "message": f"{len(out.results)} lead(s). Search results are not proof that a job is genuine.", "count": n})
    db.commit()
    res.notes = list(dict.fromkeys(res.notes))
    return res
