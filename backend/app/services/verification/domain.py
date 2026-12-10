from __future__ import annotations

import asyncio
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit

# second-level suffixes where the registrable domain has three labels
_SLD = {"co.in", "org.in", "gov.in", "nic.in", "ac.in", "edu.in", "net.in", "res.in", "co.uk", "org.uk", "ac.uk", "gov.uk", "com.au", "co.nz", "co.za", "com.sg", "com.br"}
_HOMOGLYPH = str.maketrans({"0": "o", "1": "l", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s"})
_RECRUIT_WORDS = {"careers", "career", "jobs", "job", "hr", "hiring", "recruit", "recruitment", "recruiter", "talent", "team", "official", "work", "india", "apply", "vacancy", "vacancies", "placement", "placements", "internship", "internships", "portal", "online", "services", "group", "global"}
_GENERIC_TOKENS = {"pvt", "ltd", "limited", "private", "inc", "llc", "corp", "corporation", "company", "co", "technologies", "technology", "tech", "solutions", "services", "systems", "group", "india", "the", "and", "of", "global", "labs", "software", "enterprises", "industries"}


def host_of(url_or_host: str) -> str:
    u = url_or_host.strip()
    if "@" in u and "/" not in u:
        return u.rsplit("@", 1)[-1].lower().strip(".")
    if not re.match(r"[a-z]+://", u, re.I):
        u = "https://" + u
    try:
        return (urlsplit(u).hostname or "").lower().removeprefix("www.").strip(".")
    except ValueError:
        return ""


def registrable(host: str) -> str:
    parts = [p for p in host.lower().strip(".").split(".") if p]
    if len(parts) <= 2:
        return ".".join(parts)
    if ".".join(parts[-2:]) in _SLD:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def _decode_idn(host: str) -> str:
    """Decode punycode labels (xn--...) so a spoofed look-alike can be compared with the real name."""
    try:
        return host.encode("ascii").decode("idna") if "xn--" in host else host
    except (UnicodeError, UnicodeDecodeError):
        return host


def label_of(host: str) -> str:
    return registrable(host).split(".")[0]


def same_org_domain(a: str, b: str) -> bool:
    return bool(a and b) and registrable(host_of(a)) == registrable(host_of(b))


def levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def is_lookalike(candidate: str, official: str) -> bool:
    """True when `candidate` is a different domain that imitates `official` (typo, homoglyph, added words, TLD swap)."""
    c, o = registrable(host_of(candidate)), registrable(host_of(official))
    if not c or not o or c == o:
        return False
    from .entity import skeleton

    c = _decode_idn(c)
    cl, ol = skeleton(label_of(c)), label_of(o)
    if cl == ol:  # same name, different TLD
        return True
    if cl.translate(_HOMOGLYPH) == ol.translate(_HOMOGLYPH):
        return True
    norm = lambda s: re.sub(r"[-_]", "", s)
    if norm(cl) == norm(ol):
        return True
    if len(ol) >= 5 and (ol in cl or norm(ol) in norm(cl)) and cl != ol:  # e.g. acmerobotics-hiring vs acmerobotics
        return True
    # short names: official label plus a recruitment word (acme-careers, jobsacme, acmehr)
    if len(ol) >= 3 and ol in cl:
        parts = [t for t in re.split(r"[-_]", cl.replace(ol, "", 1)) if t]
        if parts and all(t in _RECRUIT_WORDS for t in parts):  # tcs-careers-india, acmehr
            return True
    if len(ol) >= 6 and levenshtein(norm(cl), norm(ol)) <= 1:
        return True
    return False


def name_tokens(company: str) -> list[str]:
    toks = re.findall(r"[a-z0-9]+", (company or "").lower())
    core = [t for t in toks if t not in _GENERIC_TOKENS and len(t) > 1]
    return core or toks


def domain_matches_company(domain: str, company: str) -> bool:
    """Does the domain label plausibly spell the company's name? ("nimbuscloudworks.com" ~ "Nimbus Cloudworks").

    Also accepts the abbreviation and known aliases of the employer ("tcs.com" ~ "Tata Consultancy Services"), via
    entity resolution. This only says the NAME is plausible; the identity check still needs real evidence.
    """
    from .entity import label_names, resolve_employer, skeleton

    reg = registrable(host_of(domain))
    label = re.sub(r"[^a-z0-9]", "", skeleton(label_of(reg)))
    toks = name_tokens(company)
    if not label:
        return False
    if toks:
        joined = "".join(toks)
        if joined == label or joined in label or (len(label) >= 4 and label in joined):
            return True
        if toks[0] in label and len(toks[0]) >= 4:
            return True
    if reg in resolve_employer(company).candidate_domains or any(registrable(host_of(d)) == reg for d in resolve_employer(company).candidate_domains):
        return True
    return label in label_names(company) and len(label) >= 3


def title_match_ratio(wanted: str, found: str) -> float:
    tw = [t for t in re.findall(r"[a-z0-9+#]+", wanted.lower()) if t not in {"the", "a", "an", "and", "of", "for", "at", "in"}]
    tf = set(re.findall(r"[a-z0-9+#]+", found.lower()))
    if not tw:
        return 0.0
    return sum(1 for t in tw if t in tf) / len(tw)


# ---------- lookups (injectable) ----------
class DnsLookup:
    """Async DNS using dnspython. Returns None on timeout so callers can treat it as UNKNOWN, not FAIL."""

    async def a_records(self, domain: str) -> list[str] | None:
        import dns.exception
        import dns.resolver

        def run():
            r = dns.resolver.Resolver()
            r.lifetime = 4
            try:
                return [x.to_text() for x in r.resolve(domain, "A")]
            except dns.resolver.NXDOMAIN:
                return []
            except dns.resolver.NoAnswer:
                try:
                    return [x.to_text() for x in r.resolve(domain, "AAAA")]
                except Exception:
                    return []
            except (dns.exception.Timeout, dns.resolver.NoNameservers, Exception):
                return None

        return await asyncio.get_running_loop().run_in_executor(None, run)

    async def has_mx(self, domain: str) -> bool | None:
        import dns.exception
        import dns.resolver

        def run():
            r = dns.resolver.Resolver()
            r.lifetime = 4
            try:
                return len(list(r.resolve(domain, "MX"))) > 0
            except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
                return False
            except Exception:
                return None

        return await asyncio.get_running_loop().run_in_executor(None, run)


def parse_rdap_age_days(rdap: dict, now: datetime | None = None) -> int | None:
    now = now or datetime.now(timezone.utc)
    for ev in rdap.get("events", []) or []:
        if str(ev.get("eventAction", "")).lower() == "registration":
            try:
                dt = datetime.fromisoformat(str(ev["eventDate"]).replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return max(0, (now - dt).days)
            except (ValueError, KeyError):
                return None
    return None
