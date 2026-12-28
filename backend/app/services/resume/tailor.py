"""Truthful resume tailoring.

The confirmed profile is the only source of content. Tailoring means selecting, ordering and (optionally)
tightening the wording of facts the user already confirmed. Numbers, dates, names and skills are never added:
any rewrite that introduces one is rejected and the original wording is kept.
"""
from __future__ import annotations

import re
from datetime import date

from pydantic import BaseModel, Field

from ...providers.llm.router import LLMRouter
from ..matching.skills import extract_skills, normalise_skill
from ..verification.domain import title_match_ratio

_NUM = re.compile(r"\d[\d,\.]*\s*%?|\b(?:19|20)\d{2}\b")
_WORD = re.compile(r"[A-Za-z][A-Za-z+#.\-]{2,}")
_FILLER = {"the", "and", "with", "for", "using", "built", "developed", "implemented", "created", "designed", "worked", "led", "managed", "improved", "reduced", "increased", "that", "this", "from", "into", "across", "team", "project", "system", "application", "applications", "features", "feature", "users", "data", "code", "tools", "tool", "services", "service", "solution", "solutions", "based", "end", "web", "app", "api"}


class _Rewrite(BaseModel):
    class Item(BaseModel):
        id: str
        text: str = Field(..., max_length=400)

    bullets: list[Item] = Field(default_factory=list)
    summary: str = Field("", max_length=600)


def month_year(d: date | None) -> str:
    return d.strftime("%b %Y") if d else ""


def dates_text(start: date | None, end: date | None, current: bool) -> str:
    s, e = month_year(start), ("Present" if current else month_year(end))
    return f"{s} – {e}".strip(" –") if (s or e) else ""


def new_claims(new_text: str, source_text: str, allowed_skills: set[str]) -> list[str]:
    """Everything in `new_text` that is not supported by `source_text` or the user's confirmed skills."""
    problems = []
    src = source_text.lower()
    src_nums = {re.sub(r"[\s,]", "", n).lower() for n in _NUM.findall(source_text)}
    for n in _NUM.findall(new_text):
        if re.sub(r"[\s,]", "", n).lower() not in src_nums:
            problems.append(f"number '{n.strip()}'")
    src_skills = set(extract_skills(source_text))
    for s in extract_skills(new_text):
        if s not in allowed_skills and s not in src_skills and s.lower() not in src:
            problems.append(f"skill '{s}'")
    # capitalised proper nouns (employers, products) must come from the source
    for w in re.findall(r"\b[A-Z][a-zA-Z0-9&]{2,}\b", new_text):
        if w.lower() not in src and w.lower() not in _FILLER and w not in {"The", "And", "With", "For", "Led", "Built", "Used", "Worked", "Designed", "Developed", "Implemented"} and w.lower() not in {x.lower() for x in allowed_skills}:
            if not new_text.strip().startswith(w):
                problems.append(f"name '{w}'")
    return problems


def _relevance(text: str, job_skills: list[str], job_title: str) -> float:
    t = text.lower()
    hits = sum(1 for s in job_skills if s.lower() in t)
    return hits * 2 + (title_match_ratio(job_title, t[:200]) if job_title else 0)


def _sentences(text: str) -> list[str]:
    parts = [p.strip(" -•") for p in re.split(r"(?<=[.!?])\s+|\n+", text) if len(p.strip()) > 15]
    return parts[:5]


async def build_resume(
    facts: dict,
    job: dict | None,
    *,
    router: LLMRouter | None = None,
    allow_cloud: bool = False,
    use_ai: bool = False,
) -> tuple[dict, list[dict], list[str], str]:
    """Return (content, source_facts, warnings, generated_by). `facts` comes from services.profile.confirmed_facts."""
    job = job or {}
    job_skills = [normalise_skill(s) for s in (job.get("required_skills") or []) + (job.get("preferred_skills") or [])]
    job_title = job.get("role") or ""
    warnings: list[str] = []
    source_facts: list[dict] = []
    prof = facts["profile"]

    def cite(kind: str, fid: str, label: str):
        source_facts.append({"kind": kind, "id": fid, "label": label})

    skills_by_name = {normalise_skill(s["name"]): s for s in facts["skills"]}
    confirmed_skill_names = set(skills_by_name)
    for p in facts["projects"]:
        confirmed_skill_names |= {normalise_skill(t) for t in p["technologies"]}

    # ----- skills: job-relevant first, then the rest -----
    ordered = sorted(skills_by_name, key=lambda n: (0 if n in job_skills else 1, n))
    groups: dict[str, list[str]] = {}
    for n in ordered[:24]:
        groups.setdefault((skills_by_name[n]["category"] or "Skills").title(), []).append(n)
        cite("skill", skills_by_name[n]["id"], n)
    missing = [s for s in job_skills if s not in confirmed_skill_names]
    if missing:
        warnings.append("Skills the job asks for that are not in your confirmed profile (they were NOT added): " + ", ".join(dict.fromkeys(missing)) + ".")

    # ----- experience (all, most relevant first) -----
    exps = sorted(facts["experiences"], key=lambda e: -_relevance(f"{e['role']} {e['description']} {' '.join(e['bullets'])}", job_skills, job_title))
    experience = []
    for e in exps[:6]:
        raw = list(e["bullets"]) or _sentences(e["description"])
        bullets = sorted(raw, key=lambda b: -_relevance(b, job_skills, job_title))[:5]
        cite("experience", e["id"], f"{e['role']} at {e['organisation']}".strip())
        experience.append({"id": e["id"], "role": e["role"], "organisation": e["organisation"], "dates": dates_text(e["start_date"], e["end_date"], e["current"]),
                           "bullets": [{"text": b, "fact_id": e["id"], "original": b} for b in bullets]})

    # ----- projects (top by relevance) -----
    projs = sorted(facts["projects"], key=lambda p: -_relevance(f"{p['name']} {p['description']} {' '.join(p['technologies'])} {' '.join(p['bullets'])}", job_skills, job_title))
    projects = []
    for p in projs[:4]:
        raw = list(p["bullets"]) or _sentences(p["description"] or p["contribution"])
        cite("project", p["id"], p["name"])
        projects.append({"id": p["id"], "name": p["name"], "technologies": [normalise_skill(t) for t in p["technologies"]], "url": p["url"],
                         "bullets": [{"text": b, "fact_id": p["id"], "original": b} for b in raw[:4]]})

    education = []
    for ed in facts["educations"]:
        cite("education", ed["id"], f"{ed['degree']} {ed['institution']}".strip())
        years = " – ".join(str(y) for y in (ed["start_year"], ed["end_year"]) if y)
        education.append({"id": ed["id"], "institution": ed["institution"], "degree": ed["degree"], "field_of_study": ed["field_of_study"], "years": years, "grade": ed["grade"]})
    ach = []
    for a in facts["achievements"][:8]:
        cite("achievement", a["id"], a["title"])
        ach.append({"id": a["id"], "kind": a["kind"], "title": a["title"], "issuer": a["issuer"], "year": a["year"]})

    content = {
        "header": {"name": prof["full_name"], "email": prof["email"], "phone": prof["phone"], "location": ", ".join(x for x in (prof["city"], prof["country"]) if x),
                  "links": [u for u in (prof["linkedin_url"], prof["github_url"], prof["portfolio_url"]) if u]},
        "headline": prof["headline"],
        "summary": prof["summary"],
        "skills": [{"category": k, "items": v} for k, v in groups.items()],
        "experience": experience, "projects": projects, "education": education, "achievements": ach,
    }
    if not (experience or projects):
        warnings.append("Your confirmed profile has no experience or projects yet, so the resume is mostly education and skills.")
    if not prof["full_name"] or not prof["email"]:
        warnings.append("Your name and email are needed for a usable resume.")

    generated_by = "template"
    if use_ai and router is not None and (experience or projects):
        generated_by, ai_warn = await _ai_polish(content, router, allow_cloud, confirmed_skill_names, job_title)
        warnings += ai_warn
    return content, source_facts, list(dict.fromkeys(warnings)), generated_by


async def _ai_polish(content: dict, router: LLMRouter, allow_cloud: bool, allowed: set[str], job_title: str) -> tuple[str, list[str]]:
    items = [(b["fact_id"] + f"#{i}", b) for sec in ("experience", "projects") for ent in content[sec] for i, b in enumerate(ent["bullets"])]
    if not items:
        return "template", []
    listing = "\n".join(f"{bid}: {b['original']}" for bid, b in items)
    about = "; ".join(x for x in (
        content["headline"], content["summary"], "Skills: " + ", ".join(s for g in content["skills"] for s in g["items"]),
        *(f"{e['degree']} {e['field_of_study']} at {e['institution']} {e['years']}" for e in content["education"]),
        *(f"Project {p['name']}: {', '.join(p['technologies'])}" for p in content["projects"]), *(f"{e['role']} at {e['organisation']}" for e in content["experience"]),
    ) if x)
    res = await router.generate_json(
        task="tailor_resume",
        system=(
            "You tighten resume bullets. Keep each bullet's facts EXACTLY: do not add numbers, dates, tools, employers or results that are not in the original bullet. "
            "Only improve clarity, start with a strong verb, and keep it under 25 words. Return every id you were given. "
            "summary: a 2-sentence resume summary for the target role, without 'I', using ONLY the applicant facts given. Name the skills most relevant to the role that the applicant really has."
        ),
        prompt=f"Target role: {job_title or 'not specified'}\nApplicant facts: {about}\nBullets (id: text):\n{listing}",
        schema=_Rewrite,
        allow_cloud=allow_cloud,
    )
    if res.degraded or res.value is None:
        return "template", [res.reason] if res.reason else []
    rewritten = {i.id: i.text.strip() for i in res.value.bullets}  # type: ignore[union-attr]
    warn, changed = [], 0
    summary = res.value.summary.strip()  # type: ignore[union-attr]
    if summary:
        source = f"{about} {listing} {job_title}"
        probs = [p for sentence in re.split(r"(?<=[.!?])\s+", summary) for p in new_claims(sentence, source, allowed)]
        if probs:
            warn.append(f"The AI summary was rejected because it added unsupported detail ({', '.join(probs[:3])}).")
        else:
            content["summary"], changed = summary, 1
    for bid, b in items:
        new = rewritten.get(bid)
        if not new or new == b["original"]:
            continue
        probs = new_claims(new, b["original"], allowed)
        if probs:
            warn.append(f"An AI rewrite was rejected because it added unsupported detail ({', '.join(probs[:3])}); your original wording was kept.")
            continue
        b["text"], changed = new, changed + 1
    return (f"template+{res.provider}" if changed else "template"), warn[:3]
