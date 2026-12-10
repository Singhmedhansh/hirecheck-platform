"""Employer entity resolution.

Turns the employer name as written in an advertisement ("TCS", "International Business Machines", "Tata Consultancy
Services Ltd") into a set of NAMES and CANDIDATE official domains that later checks must corroborate with evidence.

Resolution never approves an employer. It only widens what counts as a *plausible* match so that a genuine employer
written under its legal name is not treated as "unknown" merely because the domain spells the abbreviation. The
domain still has to resolve, its website must mention the employer, and a look-alike check must pass.
"""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

_DATA = Path(__file__).resolve().parents[2] / "data" / "employer_aliases.json"
_STOP = {"of", "and", "the", "for", "in", "at", "&"}
_LEGAL = {"pvt", "ltd", "limited", "private", "inc", "llc", "corp", "corporation", "plc", "co", "gmbh", "llp", "opc"}

# characters that render like a latin letter but are not one (Cyrillic / Greek / fullwidth). Used to spot spoofed names.
_CONFUSABLE = {
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x", "і": "i", "ј": "j", "ѕ": "s", "һ": "h", "ԁ": "d", "ɡ": "g", "ո": "n",
    "α": "a", "ο": "o", "ρ": "p", "ν": "v", "τ": "t", "ι": "i", "κ": "k", "μ": "m", "ε": "e", "β": "b",
}


@dataclass
class ResolvedEmployer:
    query: str
    canonical: str = ""
    aliases: list[str] = field(default_factory=list)
    candidate_domains: list[str] = field(default_factory=list)  # hypotheses only
    relation: str = "unresolved"  # exact | abbreviation | known_alias | unresolved
    kind: str = ""  # private | government | recruitment_agency
    warnings: list[str] = field(default_factory=list)  # e.g. mixed-script spoofing

    @property
    def key(self) -> str:
        return company_key(self.canonical or self.query)


def skeleton(text: str) -> str:
    """Lower-case latin skeleton: NFKC-normalised with look-alike letters mapped to latin."""
    t = unicodedata.normalize("NFKC", text or "").lower()
    return "".join(_CONFUSABLE.get(ch, ch) for ch in t)


def mixed_script(text: str) -> bool:
    """True when letters from more than one script are mixed inside one word (a common spoofing trick)."""
    for word in re.findall(r"\w+", text or ""):
        scripts = set()
        for ch in word:
            if ch.isalpha():
                try:
                    scripts.add(unicodedata.name(ch).split()[0])
                except ValueError:
                    pass
        if len(scripts & {"LATIN", "CYRILLIC", "GREEK"}) > 1:
            return True
    return False


def core_tokens(name: str) -> list[str]:
    toks = re.findall(r"[a-z0-9]+", skeleton(name).replace("&", " and "))
    return [t for t in toks if t not in _LEGAL]


def company_key(name: str) -> str:
    return "".join(t for t in core_tokens(name) if t not in _STOP)


def acronym(name: str) -> str:
    """Initials of the significant words: 'State Bank of India' -> 'sbi'. Empty for single-word names."""
    toks = [t for t in core_tokens(name) if t not in _STOP]
    return "".join(t[0] for t in toks) if len(toks) >= 2 else ""


@lru_cache(maxsize=1)
def _table() -> list[dict]:
    try:
        return list(json.loads(_DATA.read_text(encoding="utf-8")).get("employers", []))
    except (OSError, ValueError):
        return []


def _entry_for(name: str) -> dict | None:
    k = company_key(name)
    if not k:
        return None
    ac = acronym(name)
    for e in _table():
        names = [e["canonical"], *e.get("aliases", [])]
        if any(company_key(n) == k for n in names):
            return e
    # abbreviation written in the ad ("TCS") against a legal name in the table, or the reverse
    for e in _table():
        for n in [e["canonical"], *e.get("aliases", [])]:
            if (len(k) >= 3 and acronym(n) == k) or (ac and len(ac) >= 3 and company_key(n) == ac):
                return e
    return None


def resolve_employer(name: str) -> ResolvedEmployer:
    name = (name or "").strip()
    r = ResolvedEmployer(query=name)
    if not name:
        return r
    if mixed_script(name):
        r.warnings.append("The employer name mixes characters from different alphabets, which is a known spoofing trick.")
    entry = _entry_for(name)
    if entry:
        r.canonical = entry["canonical"]
        r.aliases = [entry["canonical"], *entry.get("aliases", [])]
        r.candidate_domains = list(entry.get("domains", []))
        r.kind = entry.get("kind", "")
        k = company_key(name)
        r.relation = "exact" if k == company_key(entry["canonical"]) else ("abbreviation" if len(k) <= 5 or acronym(entry["canonical"]) == k else "known_alias")
    else:
        r.canonical = name
        r.aliases = [name]
        ac = acronym(name)
        if len(ac) >= 3:
            r.aliases.append(ac.upper())
            r.relation = "exact"
    return r


def label_names(name: str) -> set[str]:
    """Every spelling a domain label could legitimately take for this employer (joined name, acronym, aliases)."""
    r = resolve_employer(name)
    labels: set[str] = set()
    for n in {name, *r.aliases}:
        k = company_key(n)
        if k:
            labels.add(k)
        ac = acronym(n)
        if len(ac) >= 3:
            labels.add(ac)
    return labels
