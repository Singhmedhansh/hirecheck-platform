"""Opportunity credibility verification.

Seven checks; six carry the documented weights (30/20/15/15/10/10) and the seventh (recruitment-process risk)
carries none but counts toward coverage. Each check returns PASS / CONCERN / FAIL / UNKNOWN / NOT_APPLICABLE.

Scoring: points = weight x (1.0 PASS, 0.5 CONCERN, 0 FAIL) over the weight of every APPLICABLE check.
UNKNOWN earns no points but is never recorded as FAIL; it simply lowers how much support has been shown, and
the report always carries evidence coverage next to the score. The score is an evidence-support heuristic,
NOT a probability that a job is genuine or fake.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

from email_validator import EmailNotValidError, validate_email

from ...providers.ats.base import AtsError, JobPosting, make_reader, parse_ats_url
from ...providers.llm.router import LLMRouter
from ...providers.search.base import SearchOutcome, SearchRouter
from ...rules.risk_rules import FREE_MAIL_DOMAINS, RiskFlagResult, RuleContext, evaluate_rules, parse_amounts, top_severity
from ..intake.extract import extract_from_html
from ..intake.safe_fetch import FetchBlocked, FetchResult, SafeFetcher
from .ai_review import AIReviewResult, ai_review, drop_duplicates
from .domain import (
    DnsLookup,
    domain_matches_company,
    host_of,
    is_lookalike,
    parse_rdap_age_days,
    registrable,
    same_org_domain,
    title_match_ratio,
)

log = logging.getLogger(__name__)

PASS, CONCERN, FAIL, UNKNOWN, NA = "PASS", "CONCERN", "FAIL", "UNKNOWN", "NOT_APPLICABLE"
VALUE = {PASS: 1.0, CONCERN: 0.5, FAIL: 0.0}

WEIGHTS = {"OFFICIAL_MATCH": 30, "EMPLOYER_IDENTITY": 20, "CONTACT_CONSISTENCY": 15, "DETAIL_CONSISTENCY": 15, "REPUTATION": 10, "COMPLETENESS": 10, "PROCESS_RISK": 0}
LABELS = {
    "OFFICIAL_MATCH": "Official vacancy match",
    "EMPLOYER_IDENTITY": "Employer identity",
    "CONTACT_CONSISTENCY": "Recruiter email and domain",
    "DETAIL_CONSISTENCY": "Role details across sources",
    "REPUTATION": "Independent reputation evidence",
    "COMPLETENESS": "Listing completeness",
    "PROCESS_RISK": "Recruitment-process risk",
}

MIN_CHECKS_DONE = 3  # below this, or below MIN_WEIGHT_KNOWN, we abstain with "Insufficient evidence"
MIN_WEIGHT_KNOWN = 30
# Also abstain when less than this share of the applicable weight could be checked. Without it, a listing whose
# checks mostly could not run (for example because web search was unavailable) scores low and reads "Significant
# concerns", which would treat Unknown as a failure. Real contradictions and risk signals are unaffected.
MIN_KNOWN_RATIO = 0.4

V_STRONG = "Strong supporting evidence found"
V_MIXED = "Mixed evidence — proceed carefully"
V_WEAK = "Weak or conflicting evidence"
V_CONCERNS = "Significant concerns"
V_INSUFFICIENT = "Insufficient evidence"
V_LIMITED = "Vacancy found, other details unconfirmed"


@dataclass
class EvidenceDraft:
    check_code: str
    title: str
    source_type: str  # official_career_page | ats_board | company_site | dns | rdap | search_snippet | user_text | listing
    tier: int
    excerpt: str = ""
    finding: str = ""
    source_url: str = ""
    supports: bool | None = None
    fetch_status: str = "ok"


@dataclass
class CheckResult:
    code: str
    status: str
    detail: str
    evidence: list[EvidenceDraft] = field(default_factory=list)

    @property
    def label(self) -> str:
        return LABELS[self.code]

    @property
    def weight(self) -> int:
        return WEIGHTS[self.code]

    def to_dict(self) -> dict:
        return {"code": self.code, "label": self.label, "weight": self.weight, "status": self.status, "detail": self.detail}


@dataclass
class OpportunityInput:
    company: str = ""
    role: str = ""
    location: str = ""
    employment_type: str = "unknown"
    description: str = ""
    raw_text: str = ""
    recruiter_email: str = ""
    company_domain: str = ""
    application_url: str = ""
    source_url: str = ""
    ats: str = ""
    ats_board: str = ""
    external_id: str = ""
    payment_amounts: list[int] = field(default_factory=list)
    mentions_selection_process: bool = False
    source_type: str = "manual"


@dataclass
class VerificationReport:
    score: float | None
    verdict: str
    coverage_done: int
    coverage_total: int
    risk_level: str
    severe_override: bool
    checks: list[CheckResult]
    flags: list[RiskFlagResult]
    recommendations: list[str]
    providers_used: dict = field(default_factory=dict)
    ai_review: dict | None = None  # the AI second opinion (summary, verified signals), None when it was not requested

    @property
    def evidence(self) -> list[EvidenceDraft]:
        return [e for c in self.checks for e in c.evidence]


@dataclass
class VerifyDeps:
    fetcher: SafeFetcher
    search: SearchRouter
    dns: DnsLookup = field(default_factory=DnsLookup)
    ats_client: object | None = None  # httpx.AsyncClient for tests
    llm: LLMRouter | None = None  # when set, an AI second opinion on the ad's wording is added (see ai_review.py)


# ======================= scoring (pure) =======================
def compute_score(checks: list[CheckResult], flags: list[RiskFlagResult]) -> tuple[float | None, str, int, int, str, bool]:
    applicable = [c for c in checks if c.status != NA]
    done = [c for c in applicable if c.status != UNKNOWN]
    total_w = sum(c.weight for c in applicable)
    known_w = sum(c.weight for c in done)
    earned = sum(c.weight * VALUE.get(c.status, 0.0) for c in done)
    risk = top_severity(flags)
    severe = risk == "severe"

    contradicted = any(c.status == FAIL and c.weight > 0 for c in done)  # a real contradiction is evidence, however little else is known
    insufficient = len(done) < MIN_CHECKS_DONE or known_w < MIN_WEIGHT_KNOWN or (total_w > 0 and known_w / total_w < MIN_KNOWN_RATIO and not contradicted)
    score: float | None = None if (insufficient or total_w == 0) else round(100 * earned / total_w, 1)

    listing_confirmed = any(c.code == "OFFICIAL_MATCH" and c.status == PASS for c in done)
    if severe or risk == "high" and (score is None or score < 60):
        verdict = V_CONCERNS
    elif score is None:
        verdict = V_INSUFFICIENT
    elif score >= 80 and listing_confirmed:
        verdict = V_STRONG
    elif score >= 60:
        verdict = V_MIXED
    elif score >= 40 and listing_confirmed and not contradicted:
        verdict = V_LIMITED
    elif score >= 40:
        verdict = V_WEAK
    else:
        verdict = V_CONCERNS
    if risk == "high" and verdict == V_STRONG:
        verdict = V_MIXED
    return score, verdict, len(done), len(applicable), risk, severe


def automation_blocked(verdict: str, risk_level: str, score: float | None, coverage_done: int, coverage_total: int, *, min_score: float = 0, min_coverage_ratio: float = 0) -> str | None:
    """Return a reason string if this opportunity must not enter an automated application path, else None."""
    if risk_level in ("high", "severe"):
        return "Serious risk signals were found."
    if verdict in (V_CONCERNS, V_INSUFFICIENT):
        return "The evidence is insufficient or shows significant concerns."
    if score is not None and score < min_score:
        return f"Credibility score is below your minimum of {min_score:g}."
    if coverage_total and coverage_done / coverage_total < min_coverage_ratio:
        return "Evidence coverage is below your minimum."
    return None


# ======================= helpers =======================
def _snippet(text: str, needle: str, width: int = 160) -> str:
    i = text.lower().find(needle.lower()) if needle else -1
    if i < 0:
        return text[:width].strip()
    s = max(0, i - width // 3)
    return re.sub(r"\s+", " ", text[s : s + width]).strip()


def _jobs_matching(jobs: list[JobPosting], role: str) -> list[tuple[JobPosting, float]]:
    scored = [(j, title_match_ratio(role, j.title)) for j in jobs]
    return sorted([x for x in scored if x[1] >= 0.8], key=lambda x: -x[1])


async def _fetch_safe(deps: VerifyDeps, url: str) -> tuple[FetchResult | None, str]:
    try:
        return await deps.fetcher.fetch(url), "ok"
    except FetchBlocked as e:
        return None, e.code
    except Exception:  # pragma: no cover - defensive
        log.exception("unexpected fetch failure")
        return None, "error"


# ======================= individual checks =======================
class Context:
    """Facts discovered while running checks that later checks (and the rule engine) reuse."""

    def __init__(self):
        self.official_domain: str = ""  # a domain independently tied to the employer
        self.independent_domains: set[str] = set()
        self.official_text: str = ""
        self.official_posting: JobPosting | None = None
        self.official_fee_amounts: set[int] = set()
        self.search_ran = False
        self.search_provider = ""
        self.company_site_ok = False
        self.notes: list[str] = []


async def check_official_match(o: OpportunityInput, deps: VerifyDeps, ctx: Context) -> CheckResult:
    code = "OFFICIAL_MATCH"
    if not o.role or not o.company:
        return CheckResult(code, UNKNOWN, "The employer name or role is missing, so it cannot be looked up on an official source. Add them to run this check.")
    ev: list[EvidenceDraft] = []

    # 1) Official ATS job board (Greenhouse / Lever) — a public, structured source.
    provider, board, job_id = o.ats, o.ats_board, o.external_id
    parsed = parse_ats_url(o.application_url) or parse_ats_url(o.source_url)
    if parsed and not provider:
        provider, board, job_id = parsed
    if provider in ("greenhouse", "lever") and board:
        reader = make_reader(provider, board, client=deps.ats_client)
        try:
            posting = await reader.get_job(job_id) if job_id else None
            if posting is None and job_id:
                return CheckResult(code, CONCERN, "That exact posting could not be found on the job board. It may have closed or the link may be wrong.")
            if posting is None:
                jobs = await reader.list_jobs()
                hit = _jobs_matching(jobs, o.role)
                posting = hit[0][0] if hit else None
                listing_complete = True
            else:
                listing_complete = False
            if posting:
                ratio = title_match_ratio(o.role, posting.title)
                if not domain_matches_company(f"{board}.com", o.company):
                    ev.append(EvidenceDraft(code, f"{provider.title()} job board: {posting.title}", "ats_board", 3, posting.title,
                                            f"A posting exists, but the board name could not be tied to {o.company}.", posting.url, None))
                    return CheckResult(code, CONCERN, f"A posting exists, but HireCheck could not tie the board to {o.company}. Find the posting through the employer’s own careers site.", ev)
                ctx.official_posting = posting
                ctx.official_text = posting.description
                ctx.official_fee_amounts |= set(parse_amounts(posting.description))
                host = host_of(posting.url)
                if host and not any(h in host for h in ("greenhouse.io", "lever.co")):
                    ctx.independent_domains.add(registrable(host))
                ev.append(EvidenceDraft(code, f"{provider.title()} job board: {posting.title}", "ats_board", 1,
                                        _snippet(posting.description, o.role) or posting.title,
                                        f"The role appears on the {provider.title()} job board '{board}' (title match {ratio:.0%}). The board is the employer's public posting channel; confirm the board belongs to {o.company}.",
                                        posting.url, True))
                if ratio >= 0.8:
                    return CheckResult(code, PASS, f"This exact role is published on the {provider.title()} job board '{board}'.", ev)
                return CheckResult(code, CONCERN, f"A similar role exists on the {provider.title()} board but the title differs ('{posting.title}').", ev)
            if listing_complete:
                ev.append(EvidenceDraft(code, f"{provider.title()} board '{board}' read", "ats_board", 1, "", f"The board was read but no posting matching '{o.role}' was listed. It may be closed or titled differently.", "", False))
                return CheckResult(code, CONCERN, f"The role was not found on the {provider.title()} job board '{board}'. It may have closed.", ev)
        except AtsError as e:
            if e.kind == "not_found" and job_id:
                ev.append(EvidenceDraft(code, f"{provider.title()} posting not found", "ats_board", 1, "", "The job id in the link is not on this board (it may have been closed or the link is wrong).", "", False, "not_found"))
                return CheckResult(code, CONCERN, "The link points to a posting that is not on the employer's job board (it may be closed or mistyped).", ev)
            ev.append(EvidenceDraft(code, f"{provider.title()} board unavailable", "ats_board", 1, "", str(e), "", None, e.kind))

    # 2) The employer's own careers page on a domain tied to the employer
    domains = []
    for d in (o.company_domain, host_of(o.application_url) if o.application_url else ""):
        if d and registrable(d) not in domains and registrable(d) not in {"greenhouse.io", "lever.co", "linkedin.com", "indeed.com", "naukri.com", "internshala.com"}:
            domains.append(registrable(d))
    for dom in domains[:2]:
        urls = [o.application_url] if o.application_url and same_org_domain(o.application_url, dom) else []
        urls += [f"https://{dom}/careers", f"https://www.{dom}/careers", f"https://{dom}/jobs"]
        for u in dict.fromkeys(urls):
            res, status = await _fetch_safe(deps, u)
            if res is None or res.status >= 400 or "html" not in res.content_type.lower() or not same_org_domain(res.url, dom):
                if res is None:
                    ev.append(EvidenceDraft(code, f"Could not open {u}", "official_career_page", 3, "", f"Fetch result: {status}.", u, None, status))
                continue
            text, hints = extract_from_html(res.text, res.url)
            ratio = max(title_match_ratio(o.role, text), title_match_ratio(o.role, hints.get("role_title") or ""))
            name_ok = domain_matches_company(dom, o.company)
            tier = 1 if name_ok else 3
            if ratio >= 0.8:
                ctx.official_text, ctx.official_domain = text, dom
                ctx.independent_domains.add(dom)
                ctx.official_fee_amounts |= set(parse_amounts(text))
                ev.append(EvidenceDraft(code, f"Careers page on {dom}", "official_career_page", tier, _snippet(text, o.role.split()[0]), f"The role title appears on this page. The domain {'matches' if name_ok else 'does not obviously match'} the employer name.", res.url, True))
                if name_ok:
                    return CheckResult(code, PASS, f"The role is listed on {dom}, a domain that matches the employer's name.", ev)
                return CheckResult(code, CONCERN, f"The role is listed on {dom}, but that domain does not clearly belong to {o.company}. Confirm the site is the employer's.", ev)
            ev.append(EvidenceDraft(code, f"Careers page on {dom}", "official_career_page", tier, text[:140], "The page opened but the role title was not found on it (the page may load listings with JavaScript).", res.url, None))

    # 3) Web search for the role on the employer's own site (a lead, not proof)
    if deps.search.any_configured:
        out = await deps.search.search(f'"{o.role}" "{o.company}" careers', limit=8)
        ctx.search_ran, ctx.search_provider = True, out.provider
        leads = [r for r in out.results if domain_matches_company(registrable(host_of(r.url)), o.company)
                 and title_match_ratio(o.role, r.title + " " + r.snippet) >= 0.8]
        for result in leads[:2]:
            domain = registrable(host_of(result.url))
            page, status = await _fetch_safe(deps, result.url)
            if page is not None and page.status < 400 and "html" in page.content_type.lower() and same_org_domain(page.url, domain):
                text, hints = extract_from_html(page.text, page.url)
                if max(title_match_ratio(o.role, text), title_match_ratio(o.role, hints.get("role_title") or "")) >= 0.8:
                    ctx.official_text, ctx.official_domain = text, domain
                    ctx.independent_domains.add(domain)
                    ctx.official_fee_amounts |= set(parse_amounts(text))
                    ev.append(EvidenceDraft(code, f"Careers listing on {domain}", "official_career_page", 1,
                                            _snippet(text, o.role), "The role appears on the original page on a domain matching the employer name.", page.url, True))
                    return CheckResult(code, PASS, f"The role was found on the original page at {domain}.", ev)
            ev.append(EvidenceDraft(code, result.title, "search_snippet", 3, result.snippet,
                                    "The search result mentions this role, but the listing could not be confirmed on the original page.", result.url, None, status))
        if leads:
            return CheckResult(code, UNKNOWN, "Search found a possible match, but HireCheck could not confirm it on the original page. Check the employer’s careers site directly.", ev)
        ev.append(EvidenceDraft(code, "Web search", "search_snippet", 3, "", f"{len(out.results)} result(s); none were on a domain matching the employer's name and listing this role.", "", None, "ok" if out.available else "unavailable"))
        if out.available:
            return CheckResult(code, UNKNOWN, "No official listing for this role was found. That does not mean the role is fake; many employers do not publish every opening.", ev)
    opened = any(e.source_type == "official_career_page" and e.fetch_status == "ok" for e in ev)
    if opened:
        return CheckResult(code, UNKNOWN, "The employer's website opened, but this role was not found on it. Pages that load listings with JavaScript cannot be read and not every opening is published, so this does not mean the role is fake. Check the careers page yourself.", ev)
    return CheckResult(code, UNKNOWN, "No official source could be reached or searched for this role. Check the employer's own careers page directly.", ev)


async def check_identity(o: OpportunityInput, deps: VerifyDeps, ctx: Context) -> CheckResult:
    code = "EMPLOYER_IDENTITY"
    if not o.company:
        return CheckResult(code, UNKNOWN, "The employer name is missing.")
    ev: list[EvidenceDraft] = []
    domain = registrable(o.company_domain) if o.company_domain else ""
    if not domain and ctx.official_domain:
        domain = ctx.official_domain
    if not domain and deps.search.any_configured:
        out = await deps.search.search(f"{o.company} official website", limit=6)
        ctx.search_ran, ctx.search_provider = True, out.provider or ctx.search_provider
        for r in out.results:
            h = registrable(host_of(r.url))
            if domain_matches_company(h, o.company):
                domain = h
                ev.append(EvidenceDraft(code, r.title, "search_snippet", 3, r.snippet, f"Search suggests {h} is the employer's website (a lead, not proof).", r.url, True))
                break
    if not domain:
        return CheckResult(code, UNKNOWN, "No website could be tied to this employer, so its identity could not be corroborated.", ev)

    a = await deps.dns.a_records(domain)
    if a is None:
        ev.append(EvidenceDraft(code, f"DNS lookup for {domain}", "dns", 3, "", "The DNS lookup timed out.", "", None, "timeout"))
        return CheckResult(code, UNKNOWN, f"DNS for {domain} could not be checked right now.", ev)
    if not a:
        ev.append(EvidenceDraft(code, f"DNS lookup for {domain}", "dns", 3, "", f"{domain} does not resolve to any address.", "", False))
        return CheckResult(code, FAIL, f"The domain {domain} does not exist or does not resolve.", ev)
    ev.append(EvidenceDraft(code, f"DNS lookup for {domain}", "dns", 3, ", ".join(a[:3]), f"{domain} resolves to an address.", "", None))

    # Registration age is an auxiliary, weak signal.
    young = None
    res, status = await _fetch_safe(deps, f"https://rdap.org/domain/{domain}")
    if res is not None and res.status == 200:
        try:
            age = parse_rdap_age_days(json.loads(res.text))
        except ValueError:
            age = None
        if age is not None:
            ev.append(EvidenceDraft(code, f"RDAP registration data for {domain}", "rdap", 4, f"Registered about {age} days ago.", "Auxiliary signal only: registration age says nothing certain about legitimacy, and RDAP data can be redacted.", "", None))
            if age < 60:
                young = age

    site, status = await _fetch_safe(deps, f"https://{domain}/")
    if site is None or site.status >= 400:
        ev.append(EvidenceDraft(code, f"Website {domain}", "company_site", 3, "", f"The website could not be opened ({status}).", f"https://{domain}/", None, status))
        return CheckResult(code, CONCERN if young is not None else UNKNOWN, f"{domain} resolves but its website could not be opened to confirm the employer's name." + (f" The domain was registered only about {young} days ago." if young is not None else ""), ev)
    text, hints = extract_from_html(site.text, site.url)
    blob = f"{hints.get('page_title','')} {hints.get('site_name','')} {text[:4000]}".lower()
    toks = [t for t in re.findall(r"[a-z0-9]+", o.company.lower()) if len(t) > 2]
    name_hit = bool(toks) and sum(1 for t in toks if t in blob) / len(toks) >= 0.6
    if name_hit:
        ctx.company_site_ok = True
        ctx.independent_domains.add(domain) if domain_matches_company(domain, o.company) else None
        ev.append(EvidenceDraft(code, f"Website {domain}", "company_site", 2, hints.get("page_title") or text[:140], f"The website at {domain} mentions {o.company}.", site.url, True))
        if young is not None:
            return CheckResult(code, CONCERN, f"{domain} shows the employer's name, but the domain was registered only about {young} days ago. New domains are not proof of a problem; check the company's wider presence.", ev)
        return CheckResult(code, PASS, f"The website at {domain} matches the employer's name.", ev)
    ev.append(EvidenceDraft(code, f"Website {domain}", "company_site", 3, hints.get("page_title") or text[:140], f"The website opened but does not clearly mention {o.company}.", site.url, False))
    return CheckResult(code, CONCERN, f"{domain} is reachable but its content does not clearly match {o.company}.", ev)


async def check_contact(o: OpportunityInput, deps: VerifyDeps, ctx: Context) -> CheckResult:
    code = "CONTACT_CONSISTENCY"
    if not o.recruiter_email:
        return CheckResult(code, NA, "No recruiter email was provided, so there is nothing to compare.")
    try:
        email = validate_email(o.recruiter_email, check_deliverability=False).normalized
    except EmailNotValidError:
        return CheckResult(code, FAIL, "The recruiter email address is not a valid address.", [EvidenceDraft(code, "Email syntax", "listing", 5, o.recruiter_email, "The address is malformed.", "", False)])
    dom = registrable(email.rsplit("@", 1)[-1])
    ev = [EvidenceDraft(code, "Recruiter email domain", "listing", 5, email, f"The recruiter writes from {dom}.", "", None)]
    if dom in FREE_MAIL_DOMAINS:
        ev[0].finding = f"The recruiter uses a free email service ({dom}) rather than a company domain."
        ev[0].supports = False
        return CheckResult(code, CONCERN, f"The recruiter's address is on a free email service ({dom}). Genuine recruiters usually use the company's domain.", ev)
    for known in ctx.independent_domains:
        if dom == known:
            ev.append(EvidenceDraft(code, "Domain matches independent source", "company_site", 2, dom, f"The email domain matches {known}, which was corroborated through another source.", "", True))
            return CheckResult(code, PASS, f"The recruiter's email domain ({dom}) matches the employer's corroborated domain.", ev)
    for known in ctx.independent_domains:
        if is_lookalike(dom, known):
            ev.append(EvidenceDraft(code, "Look-alike domain", "dns", 3, f"{dom} vs {known}", f"{dom} imitates {known} (same name with different spelling, extra words or another extension).", "", False))
            return CheckResult(code, FAIL, f"The email domain {dom} looks like an imitation of {known}.", ev)
    for known in ctx.independent_domains:
        if dom != known:
            ev.append(EvidenceDraft(code, "Different domain", "listing", 3, f"{dom} vs {known}", "The recruiter's email domain differs from the employer's corroborated domain.", "", False))
            return CheckResult(code, CONCERN, f"The email domain ({dom}) differs from the employer's corroborated domain ({known}). Confirm the recruiter through the company's website.", ev)
    mx = await deps.dns.has_mx(dom)
    if mx is False:
        ev.append(EvidenceDraft(code, f"Mail records for {dom}", "dns", 3, "", f"{dom} has no mail server records, so it cannot receive email.", "", False))
        return CheckResult(code, FAIL, f"{dom} cannot receive email, so this contact is not usable.", ev)
    if domain_matches_company(dom, o.company):
        ev.append(EvidenceDraft(code, "Domain resembles employer name", "listing", 5, dom, "The domain resembles the employer's name but has not been corroborated by an independent source.", "", None))
        return CheckResult(code, UNKNOWN, f"{dom} resembles the employer's name, but no independent source confirms it belongs to the employer.", ev)
    return CheckResult(code, UNKNOWN, f"Nothing independent was found to tie {dom} to {o.company or 'the employer'}.", ev)


async def check_detail_consistency(o: OpportunityInput, deps: VerifyDeps, ctx: Context) -> CheckResult:
    code = "DETAIL_CONSISTENCY"
    post = ctx.official_posting
    if post is None and not ctx.official_text:
        return CheckResult(code, UNKNOWN, "No official source was retrieved to compare the details against.")
    ev: list[EvidenceDraft] = []
    issues, ok = [], []
    if post:
        if o.role and title_match_ratio(o.role, post.title) >= 0.8:
            ok.append("title")
        elif o.role:
            issues.append(f"title ('{post.title}' on the official source)")
        if o.location and post.location:
            a = set(re.findall(r"[a-z]+", o.location.lower()))
            b = set(re.findall(r"[a-z]+", post.location.lower()))
            if a & b or "remote" in a & b:
                ok.append("location")
            else:
                issues.append(f"location ('{post.location}' on the official source)")
    else:
        text = ctx.official_text.lower()
        if o.location and o.location.lower() in text:
            ok.append("location")
        elif o.location and any(c in text for c in ("bengaluru", "mumbai", "pune", "hyderabad", "chennai", "delhi", "gurugram", "noida", "kolkata")) and o.location.lower() not in text:
            issues.append("location (a different city is named on the official page)")
        if o.role and title_match_ratio(o.role, ctx.official_text) >= 0.8:
            ok.append("title")
    ev.append(EvidenceDraft(code, "Comparison with official source", "listing", 2, "", f"Matching: {', '.join(ok) or 'none'}. Conflicting: {', '.join(issues) or 'none'}.", post.url if post else "", not issues))
    if issues:
        return CheckResult(code, CONCERN, "Some details differ from the official source: " + "; ".join(issues) + ".", ev)
    if ok:
        return CheckResult(code, PASS, f"The {' and '.join(ok)} agree with the official source.", ev)
    return CheckResult(code, UNKNOWN, "The official source did not state details that can be compared.", ev)


_COMPLAINT = re.compile(r"\b(scam|fraud|fake|cheat\w*|phishing|ripoff|rip-off|complaint\w*|blacklist\w*|beware|duped|extort\w*)\b", re.I)


def reputation_query(o: OpportunityInput) -> str:
    return f'"{o.company}" recruitment scam OR fraud OR complaints'


async def check_reputation(o: OpportunityInput, deps: VerifyDeps, ctx: Context, prefetch: "asyncio.Future[SearchOutcome] | None" = None) -> CheckResult:
    """`prefetch` is the same search already started in the background, so a slow provider does not hold up the other checks."""
    code = "REPUTATION"
    if not o.company:
        return CheckResult(code, UNKNOWN, "The employer name is missing.")
    if not deps.search.any_configured:
        return CheckResult(code, UNKNOWN, "No search provider is configured on this server, so independent reports could not be searched.")
    out: SearchOutcome = await prefetch if prefetch is not None else await deps.search.search(reputation_query(o), limit=8)
    ctx.search_ran, ctx.search_provider = True, out.provider or ctx.search_provider
    if not out.available:
        return CheckResult(code, UNKNOWN, out.message or "Search was unavailable.")
    own = ctx.independent_domains | ({registrable(o.company_domain)} if o.company_domain else set())
    ev: list[EvidenceDraft] = []
    complaints, independent = [], []
    cname = o.company.lower()
    for r in out.results:
        h = registrable(host_of(r.url))
        if h in own:
            continue
        blob = f"{r.title} {r.snippet}"
        name_toks = [t for t in re.findall(r"[a-z0-9]+", cname) if len(t) > 3]
        mentions = cname in blob.lower() or (bool(name_toks) and all(t in blob.lower() for t in name_toks[:2]))
        if not mentions:
            continue
        independent.append(r)
        if _COMPLAINT.search(blob):
            complaints.append(r)
            ev.append(EvidenceDraft(code, r.title, "search_snippet", 4, r.snippet, "A public page mentions the employer together with scam/fraud wording. This is an allegation to investigate, not proof.", r.url, False))
    if complaints:
        return CheckResult(code, CONCERN, f"{len(complaints)} public page(s) mention {o.company} alongside scam or complaint wording. These are reports, not proof; read them and check dates and sources.", ev)
    if len({registrable(host_of(r.url)) for r in independent}) >= 2:
        for r in independent[:3]:
            ev.append(EvidenceDraft(code, r.title, "search_snippet", 3, r.snippet, "An independent page mentions the employer without complaint wording.", r.url, True))
        return CheckResult(code, PASS, "Independent pages mention the employer and none of the results carry scam or complaint wording. The absence of complaints is not proof of legitimacy.", ev)
    return CheckResult(code, UNKNOWN, "Too few independent pages were found to judge reputation. This does not mean the employer is untrustworthy.", ev)


def check_completeness(o: OpportunityInput) -> CheckResult:
    present = {
        "employer name": bool(o.company),
        "role title": bool(o.role),
        "location": bool(o.location),
        "an application path (link or official email)": bool(o.application_url or o.recruiter_email),
        "a described selection process": o.mentions_selection_process,
        "role description": len(o.description) > 200,
    }
    have = [k for k, v in present.items() if v]
    missing = [k for k, v in present.items() if not v]
    ev = [EvidenceDraft("COMPLETENESS", "Listing contents", "listing", 5, "", f"Present: {', '.join(have) or 'nothing'}. Missing: {', '.join(missing) or 'nothing'}.", "", None)]
    if len(have) >= 5:
        return CheckResult("COMPLETENESS", PASS, "The listing states most of what a candidate needs to trace it.", ev)
    if len(have) >= 3:
        return CheckResult("COMPLETENESS", CONCERN, "Some key details are missing: " + ", ".join(missing) + ".", ev)
    return CheckResult("COMPLETENESS", FAIL, "The listing is too thin to trace. Missing: " + ", ".join(missing) + ".", ev)


def check_process_risk(flags: list[RiskFlagResult], text: str) -> CheckResult:
    code = "PROCESS_RISK"
    if not text or len(text.strip()) < 20:
        return CheckResult(code, UNKNOWN, "There is not enough text to look for risky requests.")
    ev = [EvidenceDraft(code, f"Rule {f.rule_code}", "user_text", 5, f.matched_text, f.explanation, "", f.severity == "info") for f in flags]
    serious = [f for f in flags if f.severity in ("high", "severe")]
    mild = [f for f in flags if f.severity in ("low", "medium")]
    if serious:
        return CheckResult(code, FAIL, f"{len(serious)} serious signal(s): " + ", ".join(f.rule_code for f in serious) + ".", ev)
    if mild:
        return CheckResult(code, CONCERN, f"{len(mild)} warning signal(s): " + ", ".join(f.rule_code for f in mild) + ".", ev)
    return CheckResult(code, PASS, "No payment, credential, guarantee or pressure signals were found in the text. (This only covers what the text says.)", ev)


# ======================= orchestrator =======================
def build_recommendations(checks: list[CheckResult], flags: list[RiskFlagResult], verdict: str) -> list[str]:
    recs: list[str] = []
    codes = {f.rule_code for f in flags}
    if "PAYMENT_TO_PERSONAL_ACCOUNT" in codes or "UPFRONT_FEE_REQUESTED" in codes:
        recs.append("Do not pay anything. Confirm any fee on the employer's own website first, and pay only through its official payment page, never to a person.")
    if "SENSITIVE_CREDENTIAL_REQUEST" in codes or "REMOTE_ACCESS_OR_APP_INSTALL" in codes:
        recs.append("Never share OTPs, PINs, passwords or install apps for a job. Stop contact and report the message.")
    if codes & {"AI_ADVANCE_PAYMENT", "AI_TASK_OR_MONEY_HANDLING"} and not codes & {"PAYMENT_TO_PERSONAL_ACCOUNT", "UPFRONT_FEE_REQUESTED"}:
        recs.append("Do not pay for equipment, training or a fee, and never receive or forward money for an employer. Genuine employers do not ask for this.")
    if "AI_CREDENTIALS_OR_DOCUMENTS" in codes and not codes & {"SENSITIVE_CREDENTIAL_REQUEST", "REMOTE_ACCESS_OR_APP_INSTALL"}:
        recs.append("Do not share OTPs, passwords, bank details or identity documents until you hold a written offer from the employer's official channel.")
    by = {c.code: c for c in checks}
    if by["OFFICIAL_MATCH"].status in (UNKNOWN, CONCERN):
        recs.append("Open the employer's own careers page (type the address yourself) and look for this role.")
    if by["CONTACT_CONSISTENCY"].status in (CONCERN, FAIL):
        recs.append("Verify the recruiter on the company's website or LinkedIn page and reply only to an address on the company's domain.")
    if verdict == V_INSUFFICIENT:
        recs.append("There is not enough public evidence yet. Add the employer's website or an official link, then run the check again.")
    if verdict in (V_STRONG, V_MIXED):
        recs.append("Even with supporting evidence, avoid sharing identity documents or bank details until you have a written offer from the employer's official channel.")
    if not recs:
        recs.append("Keep your application on the employer's official site and keep notes of who you spoke to.")
    return recs[:6]


AI_BUDGET_S = 20.0  # the AI opinion is a bonus; it never holds the report up longer than this


async def _ai_opinion(deps: VerifyDeps, text: str) -> AIReviewResult:
    try:
        return await asyncio.wait_for(ai_review(deps.llm, text), AI_BUDGET_S)
    except asyncio.TimeoutError:
        return AIReviewResult(status="degraded", note="The AI review took too long, so only the built-in rules were used.")


async def verify_opportunity(o: OpportunityInput, deps: VerifyDeps) -> VerificationReport:
    ctx = Context()
    text_parts = [part.strip() for part in (o.raw_text, o.description) if part.strip()]
    text_for_rules = "\n\n".join(dict.fromkeys(text_parts))

    # Work that does not depend on the other checks starts now and runs alongside them.
    ai_task = asyncio.create_task(_ai_opinion(deps, text_for_rules)) if deps.llm is not None else None
    rep_task = asyncio.create_task(deps.search.search(reputation_query(o), limit=8)) if o.company and deps.search.any_configured else None
    try:
        official = await check_official_match(o, deps, ctx)
        identity = await check_identity(o, deps, ctx)
        contact = await check_contact(o, deps, ctx)
        detail = await check_detail_consistency(o, deps, ctx)
        reputation = await check_reputation(o, deps, ctx, prefetch=rep_task)
        completeness = check_completeness(o)

        rule_ctx = RuleContext(official_fee_amounts=ctx.official_fee_amounts, recruiter_email=o.recruiter_email or None, claimed_company=o.company or None)
        flags = evaluate_rules(text_for_rules, rule_ctx)
        ai = await ai_task if ai_task is not None else None
    finally:
        for t in (ai_task, rep_task):
            if t is not None and not t.done():
                t.cancel()
    if ai is not None:
        drop_duplicates(ai, flags, text_for_rules)  # the AI opinion adds to the rules, it does not repeat them
        flags = flags + ai.flags
    risk = check_process_risk(flags, text_for_rules)

    checks = [official, identity, contact, detail, reputation, completeness, risk]
    score, verdict, done, total, risk_level, severe = compute_score(checks, flags)
    providers = {"search": ctx.search_provider or ("not_configured" if not deps.search.any_configured else "not_used")}
    if ai is not None:
        providers["ai"] = f"{ai.provider}:{ai.model}" if ai.status == "ok" else ai.status
    return VerificationReport(
        score=score, verdict=verdict, coverage_done=done, coverage_total=total, risk_level=risk_level, severe_override=severe,
        checks=checks, flags=flags, recommendations=build_recommendations(checks, flags, verdict),
        providers_used=providers, ai_review=ai.to_dict() if ai is not None else None,
    )
