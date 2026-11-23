"""Candidate-to-job match (separate from credibility) and the skill-gap report.

Weights: required skills 35, preferred skills 15, experience/seniority 15, education/eligibility 10,
location/work mode 10, role/domain preference 10, application completeness 5.
A component whose requirement is not stated is UNKNOWN: it is shown, listed under `unknowns`, and left out of the
denominator, so missing information is never silently scored as a failure.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from ...models import CandidateProfile, Opportunity
from ..verification.domain import title_match_ratio
from .skills import extract_skills, normalise_skill

WEIGHTS = {"required_skills": 35, "preferred_skills": 15, "experience": 15, "education": 10, "location": 10, "role": 10, "completeness": 5}
LABELS = {
    "required_skills": "Required skills", "preferred_skills": "Preferred skills", "experience": "Experience level",
    "education": "Education and eligibility", "location": "Location and work mode", "role": "Role and job type", "completeness": "Application profile completeness",
}
RELATED: dict[str, set[str]] = {
    "React": {"JavaScript", "TypeScript", "Next.js", "Angular", "Vue"}, "Next.js": {"React", "JavaScript", "TypeScript"}, "Node.js": {"JavaScript", "TypeScript", "Express"},
    "TypeScript": {"JavaScript"}, "JavaScript": {"TypeScript"}, "Django": {"Python", "Flask", "FastAPI"}, "Flask": {"Python", "Django", "FastAPI"}, "FastAPI": {"Python", "Flask", "Django"},
    "PyTorch": {"TensorFlow", "Deep Learning", "Keras"}, "TensorFlow": {"PyTorch", "Deep Learning", "Keras"}, "Deep Learning": {"PyTorch", "TensorFlow", "Machine Learning"},
    "Machine Learning": {"scikit-learn", "Deep Learning", "Data Science"}, "scikit-learn": {"Machine Learning", "Python"}, "Data Science": {"Machine Learning", "Data Analysis", "Pandas"},
    "Data Analysis": {"Pandas", "SQL", "Excel", "Power BI", "Tableau", "Statistics"}, "PostgreSQL": {"SQL", "MySQL"}, "MySQL": {"SQL", "PostgreSQL"}, "SQL": {"PostgreSQL", "MySQL", "SQLite"},
    "Docker": {"Kubernetes"}, "Kubernetes": {"Docker"}, "AWS": {"Azure", "Google Cloud"}, "Azure": {"AWS", "Google Cloud"}, "Google Cloud": {"AWS", "Azure"},
    "Spring Boot": {"Java"}, "Java": {"Spring Boot"}, "Flutter": {"Android", "React Native"}, "Android": {"Kotlin", "Java", "Flutter"}, "C++": {"C"}, "C": {"C++"},
    "REST APIs": {"FastAPI", "Flask", "Django", "Express", "Spring Boot", "Node.js"}, "Generative AI": {"Natural Language Processing", "LangChain", "Hugging Face"},
}
LEARNING: dict[str, tuple[str, str]] = {
    "Docker": ("Containerise one of your existing projects and run it with a Dockerfile and docker compose.", "Docker's official getting-started guide"),
    "Kubernetes": ("Deploy a small containerised app to a local cluster (kind or minikube).", "The official Kubernetes basics tutorial"),
    "SQL": ("Design a small database, then write joins, aggregates and window queries against it.", "A guided SQL course plus practice on a public dataset"),
    "Python": ("Build a command-line tool or small API in Python and publish it on GitHub.", "The official Python tutorial"),
    "React": ("Build a small multi-page app with state, routing and a real API.", "The official React learning guide"),
    "TypeScript": ("Convert a small JavaScript project to TypeScript with strict mode on.", "The official TypeScript handbook"),
    "Machine Learning": ("Train and evaluate a model on a public dataset; write up the method and the metric you chose.", "A beginner machine-learning course and scikit-learn's user guide"),
    "Git": ("Contribute to a small open-source repository using branches and pull requests.", "The Pro Git book (free)"),
    "REST APIs": ("Build and document a CRUD API with authentication and tests.", "The framework's official tutorial"),
    "AWS": ("Deploy a static site and a small API on the AWS free tier and note the architecture.", "AWS's introductory training"),
    "System Design": ("Write a design for a URL shortener covering data model, scaling and failure cases.", "A system-design primer"),
}


@dataclass
class Component:
    key: str
    score: float | None  # 0..1, None = unknown
    detail: str
    weight: int = 0

    def to_dict(self) -> dict:
        return {"key": self.key, "label": LABELS[self.key], "weight": WEIGHTS[self.key], "score": None if self.score is None else round(self.score, 3), "points": None if self.score is None else round(self.score * WEIGHTS[self.key], 1), "detail": self.detail}


@dataclass
class MatchResult:
    score: float
    components: list[Component]
    unknowns: list[str]
    skill_gap: dict
    eligibility_questions: list[str]

    @property
    def breakdown(self) -> list[dict]:
        return [c.to_dict() for c in self.components]


# ------------- candidate evidence -------------
def _profile_text_by_fact(profile: CandidateProfile) -> list[tuple[str, str]]:
    """(label, lowercase text) of every CONFIRMED fact that may demonstrate a skill."""
    out = []
    for e in profile.experiences:
        if e.confirmed:
            out.append((f"experience: {e.role or e.organisation}".strip(), f"{e.role} {e.organisation} {e.description} {' '.join(e.bullets or [])}".lower()))
    for p in profile.projects:
        if p.confirmed:
            out.append((f"project: {p.name}", f"{p.name} {p.description} {p.contribution} {' '.join(p.technologies or [])} {' '.join(p.bullets or [])}".lower()))
    for a in profile.achievements:
        if a.confirmed:
            out.append((f"{a.kind}: {a.title}", f"{a.title} {a.detail}".lower()))
    return out


def candidate_skill_index(profile: CandidateProfile) -> tuple[dict[str, str], dict[str, str]]:
    """Returns (confirmed skills -> evidence, unconfirmed skills -> note)."""
    confirmed: dict[str, str] = {}
    unconfirmed: dict[str, str] = {}
    facts = _profile_text_by_fact(profile)
    for s in profile.skills:
        n = normalise_skill(s.name)
        if s.confirmed:
            ev = s.evidence or next((lbl for lbl, txt in facts if n.lower() in txt), "listed in your skills")
            confirmed[n] = ev
        else:
            unconfirmed[n] = "imported from a resume but not yet confirmed"
    for lbl, txt in facts:  # skills evidenced inside confirmed projects/experience even if not listed
        for n in extract_skills(txt):
            confirmed.setdefault(n, lbl)
    return confirmed, unconfirmed


def _skill_status(skill: str, confirmed: dict, unconfirmed: dict) -> tuple[str, str]:
    n = normalise_skill(skill)
    if n in confirmed:
        return "demonstrated", confirmed[n]
    related = RELATED.get(n, set()) & set(confirmed)
    if related:
        return "partial", f"related experience: {', '.join(sorted(related))}"
    if n in unconfirmed:
        return "needs_confirmation", unconfirmed[n]
    return "not_demonstrated", ""


# ------------- level / education / location -------------
_LEVEL = {"student": 0, "intern": 0, "entry": 1, "fresher": 1, "mid": 2, "senior": 3, "lead": 3}


def job_required_level(o: Opportunity) -> tuple[int | None, str]:
    text = f"{o.role} {o.description}".lower()
    m = re.search(r"(\d{1,2})\s*\+?\s*(?:-|to|–)?\s*(\d{1,2})?\s*\+?\s*years?", text)
    if m:
        y = int(m.group(1))
        return (0 if y == 0 else 1 if y <= 1 else 2 if y <= 4 else 3), f"asks for {m.group(0).strip()} of experience"
    if o.employment_type == "internship" or re.search(r"\bintern(ship)?\b|\btrainee\b", text):
        return 0, "internship/trainee level"
    if re.search(r"\bfreshers?\b|entry[- ]level|graduate\s+(?:engineer|trainee)|campus", text):
        return 1, "entry level"
    if re.search(r"\b(senior|sr\.?|lead|principal|staff|architect|head of|manager)\b", text):
        return 3, "senior level"
    return None, ""


def candidate_level(profile: CandidateProfile) -> int | None:
    lv = (profile.experience_level or "").lower()
    if lv in _LEVEL:
        return _LEVEL[lv]
    months = 0
    for e in profile.experiences:
        if e.confirmed and e.start_date:
            end = e.end_date or date.today()
            months += max(0, (end.year - e.start_date.year) * 12 + end.month - e.start_date.month)
    if profile.experiences or profile.educations:
        return 0 if months < 6 else 1 if months < 18 else 2 if months < 60 else 3
    return None


_DEGREE_LEVELS = [(3, r"ph\.?d|doctorate"), (2, r"master|m\.?\s?tech|m\.?\s?e\b|m\.?\s?sc|mca|mba"), (1, r"bachelor|b\.?\s?tech|b\.?\s?e\b|b\.?\s?sc|bca|b\.?\s?com|bba|graduat"), (0, r"diploma")]


def _degree_level(text: str) -> int | None:
    for lvl, rx in _DEGREE_LEVELS:
        if re.search(rx, text.lower()):
            return lvl
    return None


# ------------- main -------------
def compute_match(profile: CandidateProfile, o: Opportunity) -> MatchResult:
    confirmed, unconfirmed = candidate_skill_index(profile)
    comps: list[Component] = []
    unknowns: list[str] = []
    questions: list[str] = []
    gap = {"demonstrated": [], "partial": [], "not_demonstrated": [], "needs_confirmation": [], "learning_path": [], "note": "This compares your confirmed profile with the listing. It is not a measure of your ability, and missing evidence is not the same as missing skill."}

    def skills_component(key: str, skills: list[str], label: str) -> Component:
        if not skills:
            unknowns.append(f"No {label.lower()} were found in the listing.")
            return Component(key, None, f"The listing does not state {label.lower()}.")
        pts, parts = 0.0, []
        for s in skills:
            st, ev = _skill_status(s, confirmed, unconfirmed)
            bucket = gap[st]
            if st == "demonstrated":
                pts += 1
                bucket.append({"skill": s, "evidence": ev})
            elif st == "partial":
                pts += 0.5
                bucket.append({"skill": s, "evidence": ev})
            elif st == "needs_confirmation":
                bucket.append({"skill": s, "evidence": ev})
            else:
                bucket.append({"skill": s})
            parts.append(st)
        return Component(key, pts / len(skills), f"{parts.count('demonstrated')} demonstrated, {parts.count('partial')} partly, {parts.count('needs_confirmation')} to confirm, {parts.count('not_demonstrated')} not shown, of {len(skills)}.")

    comps.append(skills_component("required_skills", o.required_skills or [], "Required skills"))
    comps.append(skills_component("preferred_skills", o.preferred_skills or [], "Preferred skills"))

    # experience
    req, why = job_required_level(o)
    cand = candidate_level(profile)
    if req is None:
        unknowns.append("The listing does not state a clear experience level.")
        comps.append(Component("experience", None, "The listing does not state a clear experience level."))
    elif cand is None:
        unknowns.append("Add education or experience to your profile so your level can be compared.")
        comps.append(Component("experience", None, f"The listing {why}; your level is not known yet."))
    else:
        diff = cand - req
        comps.append(Component("experience", 1.0 if diff >= 0 else 0.5 if diff == -1 else 0.0, f"The listing {why}; your profile reads as {['student/intern', 'entry', 'mid', 'senior'][cand]}."))

    # education / eligibility
    need = _degree_level(f"{o.description} {o.role}")
    yrs = re.findall(r"(?:batch|pass(?:ing)?[- ]?out|graduat\w+(?:\s+in)?|class\s+of)\D{0,12}((?:19|20)\d{2})", o.description, re.I) + re.findall(r"((?:19|20)\d{2})\s+(?:batch|graduates?|pass(?:ing)?[- ]?outs?)", o.description, re.I)
    if yrs:
        questions.append(f"The listing mentions a graduation batch/year ({', '.join(sorted(set(yrs)))}). Confirm that you meet it.")
    if re.search(r"visa|work\s+authori[sz]ation|citizen|right\s+to\s+work|sponsorship", o.description, re.I):
        questions.append("The listing mentions work authorisation. Confirm your status yourself; HireCheck will not assume it.")
    if need is None:
        unknowns.append("The listing does not state an education requirement.")
        comps.append(Component("education", None, "No education requirement was stated."))
    else:
        have = [_degree_level(f"{e.degree} {e.field_of_study}") for e in profile.educations if e.confirmed]
        have = [h for h in have if h is not None]
        if not have:
            unknowns.append("Add your degree to your profile to compare it with the stated requirement.")
            questions.append("The listing states a degree requirement. Confirm your qualification in your profile.")
            comps.append(Component("education", None, "A degree requirement is stated; your degree is not in your profile yet."))
        else:
            comps.append(Component("education", 1.0 if max(have) >= need else 0.3, f"The listing asks for a {['diploma', 'bachelor-level', 'master-level', 'doctorate'][need]} qualification; your highest listed is {['diploma', 'bachelor-level', 'master-level', 'doctorate'][max(have)]}."))

    # location / work mode
    modes = [m.lower() for m in (profile.work_modes or [])]
    locs = [l.lower() for l in (profile.preferred_locations or [])] + ([profile.city.lower()] if profile.city else [])
    jl = (o.location or "").lower()
    if o.work_mode == "unknown" and not jl:
        unknowns.append("The listing does not state a location or work mode.")
        comps.append(Component("location", None, "No location or work mode in the listing."))
    elif o.work_mode == "remote" and (not modes or "remote" in modes):
        comps.append(Component("location", 1.0, "Remote role and you are open to remote work."))
    elif jl and locs and any(l and (l in jl or jl in l) for l in locs):
        comps.append(Component("location", 1.0 if (not modes or o.work_mode in ("unknown", *modes)) else 0.6, f"The role is in {o.location}, one of your preferred places."))
    elif not locs and not modes:
        unknowns.append("Add preferred locations and work modes to your profile.")
        comps.append(Component("location", None, "Your location preferences are not set."))
    elif jl:
        comps.append(Component("location", 0.2 if o.work_mode != "remote" else 0.6, f"The role is in {o.location}, which is not among your preferred locations."))
    else:
        comps.append(Component("location", None, "The listing does not state a location."))

    # role / type
    roles = [r for r in (profile.target_roles or []) if r.strip()]
    types = [t.lower() for t in (profile.job_types or [])]
    if not roles and not types:
        unknowns.append("Add target roles and job types to your profile.")
        comps.append(Component("role", None, "Your target roles are not set."))
    else:
        parts, notes = [], []
        if roles:
            best = max(title_match_ratio(r, o.role) for r in roles) if o.role else 0.0
            parts.append(1.0 if best >= 0.6 else 0.5 if best >= 0.3 else 0.0)
            notes.append(f"title similarity to your target roles {best:.0%}")
        if types and o.employment_type != "unknown":
            ok = o.employment_type in types or o.employment_type.replace("-", " ") in [t.replace("-", " ") for t in types]
            parts.append(1.0 if ok else 0.0)
            notes.append("job type " + ("matches" if ok else "differs from your preference"))
        comps.append(Component("role", sum(parts) / len(parts) if parts else None, "; ".join(notes) or "Not enough information."))

    # completeness
    checks = [bool(profile.full_name), bool(profile.email), bool(profile.phone), len(profile.skills) >= 3, bool(profile.educations or profile.experiences)]
    comps.append(Component("completeness", sum(checks) / len(checks), f"{sum(checks)} of {len(checks)} application essentials are in your profile."))

    known = [c for c in comps if c.score is not None]
    wsum = sum(WEIGHTS[c.key] for c in known)
    score = round(100 * sum(c.score * WEIGHTS[c.key] for c in known) / wsum, 1) if wsum else 0.0

    # learning path for what is not shown
    for item in gap["not_demonstrated"] + gap["needs_confirmation"]:
        s = item["skill"]
        proj, res = LEARNING.get(s, (f"Build a small project that uses {s} and describe what you built in your portfolio.", f"The official {s} documentation and one guided tutorial"))
        gap["learning_path"].append({"skill": s, "priority": "required" if s in (o.required_skills or []) else "preferred", "project": proj, "resource": res})
    gap["learning_path"].sort(key=lambda x: 0 if x["priority"] == "required" else 1)
    return MatchResult(score=score, components=comps, unknowns=unknowns, skill_gap=gap, eligibility_questions=questions)
