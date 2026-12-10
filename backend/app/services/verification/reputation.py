"""Classify public search results about an employer before they affect a verdict.

A result that mentions an employer next to words like "scam" or "fake" can mean very different things:

* the employer WARNS that scammers use its name (impersonation) - this is not evidence against the employer;
* someone ACCUSES the employer of defrauding candidates - an allegation, strongest when independently corroborated;
* an employee or applicant GRIPES (culture, pay, rejection) - not recruitment fraud at all;
* the page is about an unrelated company with a similar name.

Copies of one story on several sites are collapsed so that four re-posts of one anonymous claim count once.
All of this is deterministic; no model output decides it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ...providers.search.base import SearchResult
from .domain import host_of, registrable

_COMPLAINT = re.compile(r"\b(scam|scams|scammer|fraud\w*|fake|cheat\w*|phishing|ripoff|rip-off|complaint\w*|blacklist\w*|beware|duped|extort\w*)\b", re.I)
_IMPERSONATION = re.compile(
    r"\b(?:fake|fraudulent|bogus|phishing|scam\w*|spoof\w*)\s+(?:job|offer|recruit\w*|hiring|email|e-mail|mail|message|letter|website|portal|interview|whatsapp|calls?)\b"
    r"|\bimpersonat\w*|\busing\s+(?:its|the\s+company'?s|our|his|her|their)\s+name\b|\bin\s+the\s+name\s+of\b|\bdo\s+not\s+respond\b|\bfraud\s+alert\b|\bcaution(?:ary)?\s+notice\b|\bpublic\s+notice\b"
    r"|\b(?:never|does\s+not|do\s+not|doesn't)\s+(?:ask|charge|request|demand)\b|\bbeware\s+of\b|\bhas\s+(?:no|not)\s+(?:association|connection)\b",
    re.I,
)
_ACCUSES_EMPLOYER = re.compile(
    r"\b(?:company|employer|firm|hr|recruiters?|management)\s+(?:\w+\s+){0,2}(?:cheated|scammed|duped|defrauded|extorted|absconded)\b|\btook\s+(?:money|fees?|deposits?)\b|\bcollected\s+(?:money|fees?|deposits?)\b"
    r"|\b(?:cheated|scammed|duped|defrauded)\s+(?:candidates|applicants|students|job\s*seekers|employees|freshers)\b|\bfir\s+(?:registered|lodged)\b|\barrest\w*|\bpolice\s+(?:complaint|case)\b|\bconsumer\s+(?:forum|court)\b",
    re.I,
)
_GRIPE = re.compile(r"\b(toxic|work[\s-]*culture|management|overwork\w*|low\s+salary|salary\s+delay\w*|layoffs?|work[\s-]*life|micromanag\w*|rejected\s+me|ghosted|no\s+response|appraisal|hike|notice\s+period)\b", re.I)
_UGC = {"reddit.com", "quora.com", "glassdoor.com", "glassdoor.co.in", "ambitionbox.com", "trustpilot.com", "mouthshut.com", "medium.com", "blogspot.com", "wordpress.com", "facebook.com", "x.com", "twitter.com", "linkedin.com", "youtube.com", "indeed.com", "naukri.com"}
_OFFICIAL_SUFFIX = (".gov", ".gov.in", ".nic.in", ".gov.uk", ".gov.au", ".police.uk")


def is_official(domain: str) -> bool:
    return domain.endswith(_OFFICIAL_SUFFIX) or domain in {"cybercrime.gov.in", "pib.gov.in"}


def is_user_generated(domain: str) -> bool:
    return domain in _UGC


@dataclass
class Item:
    result: SearchResult
    domain: str
    category: str  # impersonation_warning | allegation | grievance | neutral
    tokens: frozenset[str] = field(default_factory=frozenset)


@dataclass
class ReputationAnalysis:
    items: list[Item] = field(default_factory=list)
    mention_domains: set[str] = field(default_factory=set)

    def of(self, category: str) -> list[Item]:
        return [i for i in self.items if i.category == category]

    @property
    def allegation_clusters(self) -> list[list[Item]]:
        """Allegations with copies of one story merged (same domain, or near-identical wording)."""
        clusters: list[list[Item]] = []
        for it in self.of("allegation"):
            for c in clusters:
                if any(it.domain == o.domain or _jaccard(it.tokens, o.tokens) >= 0.5 for o in c):
                    c.append(it)
                    break
            else:
                clusters.append([it])
        return clusters


def _jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def _tokens(text: str) -> frozenset[str]:
    return frozenset(t for t in re.findall(r"[a-z0-9]+", text.lower()) if len(t) > 3)


def mentions_employer(blob: str, company: str) -> bool:
    c = company.lower().strip()
    if not c:
        return False
    low = blob.lower()
    if c in low:
        return True
    toks = [t for t in re.findall(r"[a-z0-9]+", c) if len(t) > 3]
    return bool(toks) and all(t in low for t in toks[:2])


def classify_results(results: list[SearchResult], company: str, own_domains: set[str]) -> ReputationAnalysis:
    out = ReputationAnalysis()
    for r in results:
        dom = registrable(host_of(r.url)) if r.url else ""
        blob = f"{r.title} {r.snippet}"
        if not mentions_employer(blob, company):
            continue  # about someone else with a similar name
        own = dom in own_domains
        if not own:
            out.mention_domains.add(dom)
        complaint = bool(_COMPLAINT.search(blob))
        if own:
            # the employer's own site warning about impersonation is exactly what a genuine employer publishes
            cat = "impersonation_warning" if complaint or _IMPERSONATION.search(blob) else "neutral"
        elif _ACCUSES_EMPLOYER.search(blob) and not (_IMPERSONATION.search(blob) and not _ACCUSES_EMPLOYER.search(blob)):
            cat = "allegation"
        elif _IMPERSONATION.search(blob):
            cat = "impersonation_warning"
        elif complaint:
            cat = "allegation"
        elif _GRIPE.search(blob):
            cat = "grievance"
        else:
            cat = "neutral"
        out.items.append(Item(r, dom, cat, _tokens(blob)))
    return out
