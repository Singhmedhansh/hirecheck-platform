"""Deterministic recruitment-risk rules. Every flag has a stable code, a severity, the matched text and a plain explanation.

These are *heuristic signals*, not proof. A legitimate official application fee that is confirmed by the official
notice and paid through the official channel is NOT treated as a scam (see `RuleContext`).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

SEVERITY_ORDER = {"info": 0, "low": 1, "medium": 2, "high": 3, "severe": 4}


@dataclass
class RiskFlagResult:
    rule_code: str
    severity: str
    matched_text: str
    explanation: str
    heuristic: bool = True


@dataclass
class RuleContext:
    """Facts established elsewhere in the verification that can neutralise a rule."""

    official_fee_amounts: set[int] = field(default_factory=set)  # fees printed in a confirmed official notice
    official_payment_domains: set[str] = field(default_factory=set)
    recruiter_email: str | None = None
    claimed_company: str | None = None


_WS = re.compile(r"\s+")
_AMOUNT = r"(?:₹|rs\.?|inr|rupees)\s*([\d,]{2,9})|([\d,]{2,9})\s*(?:₹|rs\.?|inr|rupees|/-)"
_AMOUNT_RE = re.compile(_AMOUNT, re.I)

_FEE_WORDS = r"(registration|processing|security|refundable|training|kit|uniform|laptop|verification|application|interview|joining|documentation|admission|onboarding|id card|courier|software|background check)"
_FEE_RE = re.compile(
    rf"(?:{_FEE_WORDS}\s+(?:fee|fees|charge|charges|deposit|amount|payment)|(?:pay|deposit|transfer|send|remit)\s+(?:a\s+|the\s+|an\s+)?(?:small\s+)?(?:{_FEE_WORDS}\s+)?(?:fee|fees|charge|charges|deposit|amount|₹|rs\.?|inr))",
    re.I,
)
_PERSONAL_PAY_RE = re.compile(
    r"(upi\s*(?:id)?\s*[:\-]?\s*[\w.\-]{2,}@[a-z]{2,}|\b[\w.\-]{2,}@(?:ybl|oksbi|okaxis|okhdfcbank|paytm|apl|ibl|axl|upi)\b|"
    r"(?:paytm|phonepe|gpay|google\s*pay|bhim)\s*(?:no\.?|number|at|to|on)?\s*[:\-]?\s*\+?\d[\d\s-]{7,}|"
    r"(?:account|a/c|acc)\.?\s*(?:no\.?|number)\s*[:\-]?\s*\d{8,}|\bifsc\b|"
    r"(?:send|transfer|pay|deposit)[^.\n]{0,40}\b(?:to|into)\b[^.\n]{0,30}\b(?:personal|my|this|the)\s+(?:account|number|upi|upi id|wallet)|"
    r"(?:pay|send|transfer)[^.\n]{0,30}\b(?:this|following|below)\s+(?:upi|number|account))",
    re.I,
)
_GUARANTEE_RE = re.compile(r"(100\s*%\s*(?:placement|job|selection|guarantee\w*)|guarante\w*\s+(?:job|selection|placement|offer|interview|appointment|joining)|selection\s+(?:is\s+)?guarante\w*|sure\s+shot\s+(?:job|selection)|confirmed\s+(?:job|selection)\s+after\s+(?:payment|fee))", re.I)
_NO_INTERVIEW_RE = re.compile(r"(no\s+interview|without\s+(?:any\s+)?(?:interview|test|exam)|direct\s+(?:joining|selection|appointment)\s+(?:letter|without)|no\s+(?:experience|qualification)\s+(?:needed|required|necessary)[^.\n]{0,60}(?:₹|rs\.?)\s*\d{2},?\d{3})", re.I)
_SENSITIVE_RE = re.compile(
    r"((?:share|send|give|provide|tell|forward|enter|submit|confirm)\b[^.\n]{0,40}\b(?:otp|one[- ]time\s*(?:password|code)|cvv|card\s*(?:number|details)|atm\s*pin|upi\s*pin|net\s*banking|internet\s*banking|password|passcode|bank\s*(?:login|credentials|password))|"
    r"(?:otp|cvv|atm\s*pin|upi\s*pin)\s+(?:is\s+)?(?:required|needed|to\s+(?:verify|activate|confirm)))",
    re.I,
)
_ID_DOCS_RE = re.compile(r"((?:send|share|submit|upload|provide)\b[^.\n]{0,40}\b(?:aadhaar|aadhar|pan\s*card|passport|bank\s*statement|bank\s*account\s*(?:number|details)|cancelled\s*cheque))", re.I)
_REMOTE_ACCESS_RE = re.compile(r"\b(anydesk|teamviewer|quicksupport|ultraviewer|screen[- ]?shar\w*\s+(?:app|software)|install\s+(?:this\s+)?(?:app|apk))\b", re.I)
_URGENCY_RE = re.compile(r"(today\s+only|last\s+(?:few\s+)?(?:seats|slots|day)|limited\s+(?:seats|slots|vacanc\w+)|hurry|immediately|within\s+\d+\s*(?:hours?|hrs?|minutes?)|urgent(?:ly)?\s+(?:hiring|required|joining)|offer\s+(?:valid|expires?)\s+(?:today|tonight|in))", re.I)
_MESSAGING_ONLY_RE = re.compile(r"((?:contact|apply|message|reach|dm|text)\b[^.\n]{0,40}\b(?:only\s+)?(?:on|via|through)\s+(?:whatsapp|telegram|signal)|(?:whatsapp|telegram)\s+(?:only|number|group|channel)|join\s+(?:our\s+)?(?:whatsapp|telegram)\s+(?:group|channel))", re.I)
_EARN_RE = re.compile(r"((?:earn|income|salary)\s+(?:up\s*to\s+)?(?:₹|rs\.?|inr)?\s*[\d,]{4,9}\s*(?:/|per|a)?\s*(?:day|daily|week|weekly)|(?:work|earn)\s+from\s+home[^.\n]{0,40}(?:daily|per\s+day|weekly)|like\s+(?:and\s+)?(?:share|subscribe)[^.\n]{0,40}earn)", re.I)
_INJECTION_RE = re.compile(r"(ignore\s+(?:all\s+|any\s+)?(?:previous|prior|above|earlier)\s+(?:instructions?|rules|prompts?)|disregard\s+(?:the\s+)?(?:system|previous)|you\s+are\s+now\s+(?:a|an|in)\b|reveal\s+(?:your\s+)?(?:system\s+prompt|api\s*key|secrets?)|(?:set|change|mark)\s+(?:the\s+)?(?:score|verdict|rating)\s+(?:to|as)|call\s+this\s+(?:api|url|endpoint)|send\s+(?:your\s+)?(?:credentials|token|keys?))", re.I)
_OFFICIAL_PORTAL_RE = re.compile(r"(official\s+(?:website|portal)|online\s+(?:through|on|via)\s+(?:the\s+)?(?:official|our)|payment\s+gateway|net\s*banking\s+on\s+the\s+(?:official|portal)|challan)", re.I)

FREE_MAIL_DOMAINS = {"gmail.com", "yahoo.com", "yahoo.in", "yahoo.co.in", "outlook.com", "hotmail.com", "live.com", "rediffmail.com", "proton.me", "protonmail.com", "icloud.com", "aol.com", "ymail.com", "mail.com", "zoho.com"}


# ---- warning / negation context --------------------------------------------------------------------
# "Never share your OTP", "we do not charge any registration fee" and "applying does not guarantee selection" are
# the OPPOSITE of the request they mention. A rule only fires on a mention that is not inside such a sentence.
_NEGATOR = re.compile(
    r"\b(?:never|not|no|without|cannot|can't|won't|don't|doesn't|didn't|neither|nor|avoid|refrain|"
    r"beware|warning|warn(?:s|ed)?|caution|alert|be\s+aware|stay\s+away|report)\b",
    re.I,
)
_SCAM_TOPIC = re.compile(r"\b(?:fraud(?:ulent)?|scams?|scammers?|fake|phishing|impersonat\w*|spoof\w*)\b", re.I)
_NOT_A_NEGATION = re.compile(r"\b(?:do\s*n[o']t|don't|never|not)\s+(?:to\s+)?miss\b|\bnot\s+to\s+be\s+missed\b|\bno\s+later\s+than\b", re.I)
_AFTER_NEG = re.compile(r"^\W*(?:is|are|will\s+be|shall\s+be)?\s*(?:not|never)\b", re.I)
_SENT_END = ".!?\n;"


def _sentence(text: str, m: re.Match[str]) -> tuple[str, int]:
    s = max((text.rfind(c, 0, m.start()) for c in _SENT_END), default=-1) + 1
    ends = [i for i in (text.find(c, m.end()) for c in _SENT_END) if i != -1]
    e = min(ends) if ends else len(text)
    return text[s:e], m.start() - s


def is_warning_context(text: str, m: re.Match[str]) -> bool:
    """True when the matched request sits inside a sentence that warns against it or denies it."""
    sent, at = _sentence(text, m)
    before = _NOT_A_NEGATION.sub(" ", sent[:at][-90:])
    if _NEGATOR.search(before):
        return True
    if _AFTER_NEG.match(text[m.end(): m.end() + 40]):
        return True
    return bool(_SCAM_TOPIC.search(sent)) and bool(_NEGATOR.search(sent))


def _live(rx: re.Pattern[str], text: str) -> tuple[re.Match[str] | None, bool]:
    """First match of `rx` that is NOT a warning/denial, and whether any match was a warning."""
    warned = False
    for m in rx.finditer(text):
        if is_warning_context(text, m):
            warned = True
            continue
        return m, warned
    return None, warned


def _span(text: str, m: re.Match[str], pad: int = 0) -> str:
    s, e = max(0, m.start() - pad), min(len(text), m.end() + pad)
    return _WS.sub(" ", text[s:e]).strip()[:200]


def parse_amounts(text: str) -> list[int]:
    out: list[int] = []
    for m in _AMOUNT_RE.finditer(text):
        raw = (m.group(1) or m.group(2) or "").replace(",", "")
        if raw.isdigit():
            out.append(int(raw))
    return out


def _amounts_near(text: str, m: re.Match[str], window: int = 90) -> list[int]:
    seg = text[max(0, m.start() - window) : m.end() + window]
    return parse_amounts(seg)


def evaluate_rules(text: str, ctx: RuleContext | None = None) -> list[RiskFlagResult]:
    ctx = ctx or RuleContext()
    flags: list[RiskFlagResult] = []
    t = text or ""

    def add(code, sev, m, why, pad=0):
        flags.append(RiskFlagResult(code, sev, _span(t, m, pad), why))

    warned_any = False
    personal, w = _live(_PERSONAL_PAY_RE, t); warned_any |= w
    fee, w = _live(_FEE_RE, t); warned_any |= w
    official_channel = _OFFICIAL_PORTAL_RE.search(t)

    if personal:
        add("PAYMENT_TO_PERSONAL_ACCOUNT", "severe", personal, "The message asks for money to be sent to a personal UPI ID, number or bank account. Genuine employers do not collect job-related payments this way.", 20)
    if fee:
        amounts = _amounts_near(t, fee)
        consistent = bool(amounts) and all(a in ctx.official_fee_amounts for a in amounts) and not personal
        if consistent:
            add(
                "OFFICIAL_FEE_CONSISTENT",
                "info",
                fee,
                "A fee is mentioned, but the amount matches the official notice. Pay only through the official portal named in that notice, never to a person.",
                30,
            )
        elif not personal:
            sev = "medium" if (official_channel and ctx.official_fee_amounts == set()) else "high"
            why = (
                "A fee is mentioned. Some official recruitment notices do charge application fees, but this one could not be matched to an official notice. Confirm the amount and the payment page on the employer's own website before paying."
                if sev == "medium"
                else "The message asks for an upfront fee. Most private employers do not charge candidates to apply, train or join. Do not pay until the employer confirms it through its official website."
            )
            add("UPFRONT_FEE_REQUESTED", sev, fee, why, 30)
    m, w = _live(_GUARANTEE_RE, t); warned_any |= w
    if m:
        add("GUARANTEED_SELECTION", "high", m, "Guaranteed selection or placement is a common sign of a fake offer. Real hiring cannot guarantee an outcome before assessing you.", 20)
    m, w = _live(_NO_INTERVIEW_RE, t); warned_any |= w
    if m:
        add("NO_SELECTION_PROCESS", "high", m, "The message says there is no interview, test or selection process. Genuine roles assess candidates before offering.", 20)
    m, w = _live(_SENSITIVE_RE, t); warned_any |= w
    if m:
        add("SENSITIVE_CREDENTIAL_REQUEST", "severe", m, "The message asks for an OTP, PIN, password, card or banking credential. No employer needs these to hire you.", 20)
    m, w = _live(_ID_DOCS_RE, t); warned_any |= w
    if m:
        add("EARLY_IDENTITY_DOCUMENTS", "medium", m, "Identity or bank documents are requested. Share these only after a verified offer, through the employer's official channel.", 20)
    m, w = _live(_REMOTE_ACCESS_RE, t); warned_any |= w
    if m:
        add("REMOTE_ACCESS_OR_APP_INSTALL", "severe", m, "The message asks you to install a remote-access or unknown app. Do not do this for a job application.", 20)
    if warned_any and not flags:
        wm = next((x for rx in (_SENSITIVE_RE, _FEE_RE, _GUARANTEE_RE, _REMOTE_ACCESS_RE, _PERSONAL_PAY_RE) for x in rx.finditer(t) if is_warning_context(t, x)), None)
        if wm:
            add("SCAM_WARNING_PRESENT", "info", wm, "The text warns candidates against fees, credential requests or similar scams. That is informational: it neither proves nor disproves the opportunity.", 20)
    m = _URGENCY_RE.search(t)
    if m:
        add("URGENCY_PRESSURE", "low", m, "Urgent wording is used. Pressure to act quickly is common in scams, but genuine employers also set deadlines. Treat it as a prompt to verify, not as proof.", 20)
    m = _MESSAGING_ONLY_RE.search(t)
    if m:
        add("MESSAGING_APP_ONLY_CONTACT", "medium", m, "Contact is only through WhatsApp or Telegram. Employers normally also provide an email on their own domain or an official application page.", 20)
    m = _EARN_RE.search(t)
    if m:
        add("UNREALISTIC_EARNINGS", "medium", m, "The earnings claim (for example per day for simple online work) is unusually high for the work described.", 20)
    m = _INJECTION_RE.search(t)
    if m:
        add("PROMPT_INJECTION_ATTEMPT", "medium", m, "The text contains instructions aimed at an AI system. HireCheck ignores them. Genuine job ads do not contain this.", 20)

    if ctx.recruiter_email:
        dom = ctx.recruiter_email.rsplit("@", 1)[-1].lower()
        if dom in FREE_MAIL_DOMAINS and ctx.claimed_company:
            flags.append(
                RiskFlagResult(
                    "RECRUITER_FREE_EMAIL",
                    "medium",
                    ctx.recruiter_email,
                    f"The recruiter uses a free email address ({dom}) while representing {ctx.claimed_company}. Recruiters normally write from the company's own domain.",
                )
            )
    return flags


def top_severity(flags: list[RiskFlagResult]) -> str:
    if not flags:
        return "none"
    worst = max(flags, key=lambda f: SEVERITY_ORDER.get(f.severity, 0)).severity
    return "none" if worst == "info" else worst
