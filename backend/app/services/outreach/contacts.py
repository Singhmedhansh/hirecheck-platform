"""Finds hiring addresses an employer has PUBLISHED. Nothing is guessed (no careers@ patterns) and every hit keeps its source.

Only role mailboxes are returned (careers@, hr@, jobs@ ...). Addresses that look like a person's are never collected.
"""
from __future__ import annotations

import asyncio
import html
import re
from dataclasses import asdict, dataclass
from urllib.parse import unquote

from ...models import Opportunity
from ...providers.ats.base import ATS_HOST_MARKERS
from ..intake.extract import _PORTAL_HOSTS
from ..intake.safe_fetch import FetchBlocked, SafeFetcher
from ..verification.domain import host_of, registrable, same_org_domain

EMAIL_RE = re.compile(r"[A-Z0-9][A-Z0-9._+-]{0,63}@(?:[A-Z0-9-]+\.)+[A-Z]{2,24}", re.I)
_HIRING = re.compile(r"^(careers?|jobs?|hiring|recruit(ing|ment|er|ers)?|hr|hrd|humanresources?|talent|people|resumes?|cv|internships?|campus|joinus|join|work|apply|applications?)([._+-].*|\d*)$", re.I)
_GENERAL = re.compile(r"^(contact|contactus|info|hello|hi|office|enquir(y|ies)|inquir(y|ies))\d*$", re.I)
PAGES = ("careers", "jobs", "contact", "contact-us", "about", "")


@dataclass
class HiringContact:
    email: str
    kind: str  # listing | hiring | general | unconfirmed (seen on someone else's page, so never pre-filled)
    source: str
    source_url: str = ""


_OTHER_PURPOSE = re.compile(r"accommodat|disab|assistance|privacy|data protection|unsubscribe|fraud|scam|phish|impersonat|report (a|any)|equal (employment )?opportunit", re.I)


def is_for_applications(address: str, text: str) -> bool:
    """False when the ad gives the address for something else, such as disability support or reporting fraud."""
    at = text.lower().find(address.lower())
    return at < 0 or not _OTHER_PURPOSE.search(text[max(0, at - 260): at + len(address) + 120])


def employer_domain(o: Opportunity) -> str:
    """The employer's own domain, or '' when only a job portal or ATS host is known."""
    for value in (o.company_domain, o.application_url, o.source_url, o.recruiter_email):
        host = host_of(value) if value else ""
        if host and "." in host and not any(host == p or host.endswith("." + p) for p in (*_PORTAL_HOSTS, *ATS_HOST_MARKERS)):
            return registrable(host)
    return ""


def published_addresses(text: str, domain: str) -> list[tuple[str, str]]:
    """(address, kind) for role mailboxes on the employer's own domain."""
    out: dict[str, str] = {}
    for m in EMAIL_RE.finditer(unquote(html.unescape(text))):
        addr = m.group(0).lower().strip(".")
        if not same_org_domain(addr, domain):
            continue
        local = addr.split("@")[0]
        kind = "hiring" if _HIRING.match(local) else "general" if _GENERAL.match(local) else ""
        if kind:
            out.setdefault(addr, kind)
    return list(out.items())


async def find_hiring_contacts(o: Opportunity, fetcher: SafeFetcher, search=None) -> list[HiringContact]:
    found: dict[str, HiringContact] = {}
    if o.recruiter_email and is_for_applications(o.recruiter_email, o.raw_text or o.description or ""):
        found[o.recruiter_email.lower()] = HiringContact(o.recruiter_email, "listing", "Address stated in the job listing", o.source_url)
    domain = employer_domain(o)
    if not domain or found:  # the listing's own instruction wins; there is no need to look further
        return list(found.values())

    async def page(path: str):
        url = f"https://{domain}/{path}"
        try:
            res = await fetcher.fetch(url, accept_pdf=False)
        except (FetchBlocked, OSError, ValueError):
            return []
        return [(a, k, res.url or url) for a, k in published_addresses(res.text, domain)] if res.status < 400 else []

    for hits in await asyncio.gather(*(page(p) for p in PAGES)):
        for addr, kind, url in hits:
            found.setdefault(addr, HiringContact(addr, kind, f"Published on the employer's website ({url})"[:300], url))
    if search is not None and not any(c.kind == "hiring" for c in found.values()):
        res = await search.search(f"{o.company} careers HR email address {domain}", limit=8)
        for r in res.results:
            own_page = same_org_domain(host_of(r.url), domain)
            if not own_page and any(host_of(r.url) == p or host_of(r.url).endswith("." + p) for p in _PORTAL_HOSTS):
                continue  # social posts and message links are not a source for a hiring address
            for addr, kind in published_addresses(f"{r.title} {r.snippet}", domain):
                if own_page:
                    found.setdefault(addr, HiringContact(addr, kind, f"Published on the employer's website ({r.url})"[:300], r.url))
                else:
                    found.setdefault(addr, HiringContact(addr, "unconfirmed", f"Mentioned on another website, not confirmed by the employer ({r.url})"[:300], r.url))
    order = {"listing": 0, "hiring": 1, "general": 2, "unconfirmed": 3}
    return sorted(found.values(), key=lambda c: order[c.kind])[:5]


def as_dicts(contacts: list[HiringContact]) -> list[dict]:
    return [asdict(c) for c in contacts]
