"""Public job-board readers (Greenhouse, Lever, Ashby, SmartRecruiters) and authorised application-submission connectors.

Reading a public board needs no credentials. SUBMITTING needs an employer-side API credential that an ordinary
candidate does not have, so submission is a separate interface and defaults to an official-site handoff.
"""
from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

import httpx
from bs4 import BeautifulSoup


class AtsError(Exception):
    def __init__(self, kind: str, message: str = ""):
        super().__init__(message or kind)
        self.kind = kind  # not_found | rate_limited | auth | server | unavailable | invalid


@dataclass
class JobPosting:
    provider: str  # greenhouse | lever
    board: str
    external_id: str
    title: str
    location: str = ""
    url: str = ""
    apply_url: str = ""
    description: str = ""
    commitment: str = ""  # e.g. Intern / Full-time
    workplace: str = ""  # remote/hybrid/onsite if provided
    team: str = ""
    updated_at: str = ""
    retrieved_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


def html_to_text(html: str) -> str:
    if not html:
        return ""
    # Greenhouse returns HTML-escaped HTML in `content`.
    import html as _html

    unescaped = _html.unescape(html) if "&lt;" in html else html
    soup = BeautifulSoup(unescaped, "lxml")
    return re.sub(r"\n{3,}", "\n\n", soup.get_text("\n", strip=True)).strip()


class _HttpBase:
    def __init__(self, *, client: httpx.AsyncClient | None = None, timeout: float = 15.0):
        self._client = client
        self.timeout = timeout

    async def _get_json(self, url: str, **kw):
        client = self._client or httpx.AsyncClient(timeout=self.timeout)
        try:
            resp = await client.get(url, timeout=self.timeout, headers={"User-Agent": "HireCheck/1.0"}, **kw)
        except httpx.TimeoutException as e:
            raise AtsError("unavailable", "The job board timed out.") from e
        except httpx.HTTPError as e:
            raise AtsError("unavailable", "The job board could not be reached.") from e
        finally:
            if self._client is None:
                await client.aclose()
        if resp.status_code == 404:
            raise AtsError("not_found", "Board or posting not found.")
        if resp.status_code == 429:
            raise AtsError("rate_limited", "The job board is rate limiting requests.")
        if resp.status_code in (401, 403):
            raise AtsError("auth", "The job board refused access.")
        if resp.status_code >= 500:
            raise AtsError("server", "The job board had a server error.")
        if resp.status_code >= 400:
            raise AtsError("invalid", f"Unexpected response ({resp.status_code}).")
        try:
            return resp.json()
        except ValueError as e:
            raise AtsError("invalid", "The job board returned an unreadable response.") from e


class GreenhouseJobBoardProvider(_HttpBase):
    """https://developers.greenhouse.io/job-board.html — public published jobs for one board token."""

    name = "greenhouse"
    BASE = "https://boards-api.greenhouse.io/v1/boards"

    def __init__(self, token: str, **kw):
        super().__init__(**kw)
        self.token = token.strip()

    def _norm(self, j: dict) -> JobPosting:
        loc = (j.get("location") or {}).get("name", "") if isinstance(j.get("location"), dict) else ""
        depts = ", ".join(d.get("name", "") for d in j.get("departments", []) if isinstance(d, dict))
        return JobPosting(
            provider="greenhouse", board=self.token, external_id=str(j.get("id", "")), title=str(j.get("title", "")),
            location=loc, url=str(j.get("absolute_url", "")), apply_url=str(j.get("absolute_url", "")),
            description=html_to_text(str(j.get("content", ""))), team=depts, updated_at=str(j.get("updated_at", "")),
        )

    async def board_name(self) -> str:
        data = await self._get_json(f"{self.BASE}/{self.token}")
        return str(data.get("name", ""))

    async def list_jobs(self, query: str = "", *, content: bool = True) -> list[JobPosting]:
        """`content=False` returns titles and places only, which is far faster on a board with hundreds of jobs."""
        data = await self._get_json(f"{self.BASE}/{self.token}/jobs", params={"content": "true"} if content else None)
        # Cleaning hundreds of HTML descriptions is slow CPU work, so it must not block the server.
        return await asyncio.to_thread(lambda: [self._norm(j) for j in data.get("jobs", []) if isinstance(j, dict)])

    async def get_job(self, job_id: str) -> JobPosting:
        data = await self._get_json(f"{self.BASE}/{self.token}/jobs/{job_id}", params={"questions": "true"})
        p = self._norm(data)
        p_questions = data.get("questions") or []
        p.team = p.team or ""
        setattr(p, "questions", p_questions)
        return p


class LeverPostingsProvider(_HttpBase):
    """https://github.com/lever/postings-api — public published postings for one Lever site slug."""

    name = "lever"

    def __init__(self, site: str, *, eu: bool = False, **kw):
        super().__init__(**kw)
        self.site = site.strip()
        self.base = "https://api.eu.lever.co/v0/postings" if eu else "https://api.lever.co/v0/postings"

    def _norm(self, p: dict) -> JobPosting:
        cats = p.get("categories") or {}
        desc = p.get("descriptionPlain") or html_to_text(p.get("description", ""))
        lists = "\n".join(f"{l.get('text','')}\n{html_to_text(l.get('content',''))}" for l in p.get("lists", []) if isinstance(l, dict))
        created = p.get("createdAt")
        return JobPosting(
            provider="lever", board=self.site, external_id=str(p.get("id", "")), title=str(p.get("text", "")),
            location=str(cats.get("location", "") or ""), url=str(p.get("hostedUrl", "")), apply_url=str(p.get("applyUrl", "") or p.get("hostedUrl", "")),
            description=(desc + "\n" + lists).strip(), commitment=str(cats.get("commitment", "") or ""),
            workplace=str(p.get("workplaceType", "") or ""), team=str(cats.get("team", "") or ""),
            updated_at=datetime.fromtimestamp(created / 1000, tz=timezone.utc).isoformat() if isinstance(created, (int, float)) else "",
        )

    async def list_jobs(self, query: str = "") -> list[JobPosting]:
        data = await self._get_json(f"{self.base}/{self.site}", params={"mode": "json"})
        if not isinstance(data, list):
            raise AtsError("invalid", "Unexpected Lever response.")
        return await asyncio.to_thread(lambda: [self._norm(p) for p in data if isinstance(p, dict)])

    async def get_job(self, posting_id: str) -> JobPosting:
        data = await self._get_json(f"{self.base}/{self.site}/{posting_id}")
        return self._norm(data)


class AshbyBoardProvider(_HttpBase):
    """https://developers.ashbyhq.com/docs/public-job-posting-api — public published jobs for one Ashby job board."""

    name = "ashby"
    BASE = "https://api.ashbyhq.com/posting-api/job-board"

    def __init__(self, board: str, **kw):
        super().__init__(**kw)
        self.board = board.strip()

    def _norm(self, j: dict) -> JobPosting:
        return JobPosting(
            provider="ashby", board=self.board, external_id=str(j.get("id", "")), title=str(j.get("title", "")).strip(),
            location=str(j.get("location", "") or ""), url=str(j.get("jobUrl", "")), apply_url=str(j.get("applyUrl", "") or j.get("jobUrl", "")),
            description=str(j.get("descriptionPlain") or html_to_text(str(j.get("descriptionHtml", "")))), commitment=str(j.get("employmentType", "") or ""),
            workplace="remote" if j.get("isRemote") else str(j.get("workplaceType", "") or ""), team=str(j.get("department", "") or ""), updated_at=str(j.get("publishedAt", "") or ""),
        )

    async def board_name(self) -> str:
        return ""  # the public posting API does not return the employer's display name

    async def list_jobs(self, query: str = "") -> list[JobPosting]:
        data = await self._get_json(f"{self.BASE}/{self.board}")
        if not isinstance(data, dict):
            raise AtsError("invalid", "Unexpected Ashby response.")
        return [self._norm(j) for j in data.get("jobs", []) if isinstance(j, dict) and j.get("isListed", True)]

    async def get_job(self, job_id: str) -> JobPosting:
        for p in await self.list_jobs():
            if p.external_id == job_id:
                return p
        raise AtsError("not_found", "Posting not found.")


class SmartRecruitersProvider(_HttpBase):
    """https://developers.smartrecruiters.com/docs/posting-api — public postings for one SmartRecruiters company identifier."""

    name = "smartrecruiters"
    BASE = "https://api.smartrecruiters.com/v1/companies"

    def __init__(self, company: str, **kw):
        super().__init__(**kw)
        self.company = company.strip()
        self._display_name = ""

    def _norm(self, j: dict) -> JobPosting:
        loc = j.get("location") or {}
        co = j.get("company") or {}
        if co.get("name"):
            self._display_name = str(co["name"])
        sections = ((j.get("jobAd") or {}).get("sections") or {})
        desc = "\n\n".join(html_to_text(str((v or {}).get("text", ""))) for v in sections.values() if isinstance(v, dict))
        pid = str(j.get("id", ""))
        return JobPosting(
            provider="smartrecruiters", board=self.company, external_id=pid, title=str(j.get("name", "")).strip(),
            location=str(loc.get("fullLocation") or loc.get("city") or ""), url=f"https://jobs.smartrecruiters.com/{self.company}/{pid}",
            apply_url=str(j.get("applyUrl", "") or f"https://jobs.smartrecruiters.com/{self.company}/{pid}"), description=desc,
            commitment=str((j.get("typeOfEmployment") or {}).get("label", "") or ""), workplace="remote" if loc.get("remote") else ("hybrid" if loc.get("hybrid") else ""),
            team=str((j.get("department") or {}).get("label", "") or ""), updated_at=str(j.get("releasedDate", "") or ""),
        )

    async def board_name(self) -> str:
        if not self._display_name:
            data = await self._get_json(f"{self.BASE}/{self.company}/postings", params={"limit": 1})
            for j in (data.get("content") or []) if isinstance(data, dict) else []:
                self._display_name = str((j.get("company") or {}).get("name", ""))
        return self._display_name

    async def list_jobs(self, query: str = "") -> list[JobPosting]:
        params = {"limit": 100}
        if query:
            params["q"] = query
        data = await self._get_json(f"{self.BASE}/{self.company}/postings", params=params)
        if not isinstance(data, dict):
            raise AtsError("invalid", "Unexpected SmartRecruiters response.")
        return [self._norm(j) for j in data.get("content", []) if isinstance(j, dict)]

    async def get_job(self, posting_id: str) -> JobPosting:
        pid = re.match(r"\d+", posting_id or "")
        data = await self._get_json(f"{self.BASE}/{self.company}/postings/{pid.group(0) if pid else posting_id}")
        return self._norm(data)


# ---------------- URL recognition ----------------
_GH_RE = re.compile(r"^https?://(?:boards|job-boards)(?:\.eu)?\.greenhouse\.io/([\w\-]+)(?:/jobs/(\d+))?", re.I)
_LEVER_RE = re.compile(r"^https?://jobs(?:\.eu)?\.lever\.co/([\w\-]+)(?:/([0-9a-f\-]{36}))?", re.I)


_ASHBY_RE = re.compile(r"^https?://jobs\.ashbyhq\.com/([\w\-.%]+)(?:/([0-9a-f\-]{36}))?", re.I)
_SR_RE = re.compile(r"^https?://(?:jobs|careers)\.smartrecruiters\.com/([\w\-]+)(?:/(\d+)(?:-[\w\-]*)?)?", re.I)
ATS_HOST_MARKERS = ("greenhouse.io", "lever.co", "ashbyhq.com", "smartrecruiters.com")


def parse_ats_url(url: str) -> tuple[str, str, str] | None:
    """Return (provider, board_token, job_id) for a Greenhouse/Lever/Ashby/SmartRecruiters hosted job URL, else None."""
    m = _ASHBY_RE.match(url or "")
    if m:
        return "ashby", m.group(1), m.group(2) or ""
    m = _SR_RE.match(url or "")
    if m:
        return "smartrecruiters", m.group(1), m.group(2) or ""
    m = _GH_RE.match(url or "")
    if m:
        return "greenhouse", m.group(1), m.group(2) or ""
    m = _LEVER_RE.match(url or "")
    if m:
        return "lever", m.group(1), m.group(2) or ""
    return None


def make_reader(provider: str, board: str, *, client: httpx.AsyncClient | None = None):
    if provider == "greenhouse":
        return GreenhouseJobBoardProvider(board, client=client)
    if provider == "lever":
        return LeverPostingsProvider(board, client=client)
    if provider == "ashby":
        return AshbyBoardProvider(board, client=client)
    if provider == "smartrecruiters":
        return SmartRecruitersProvider(board, client=client)
    raise ValueError("unknown ATS provider")


# ---------------- submission (authorised employer-side credentials only) ----------------
@dataclass
class SubmissionResult:
    status: str  # SUBMITTED | FAILED | UNKNOWN | HANDOFF_REQUIRED
    external_id: str = ""
    message: str = ""
    http_status: int | None = None
    response: dict = field(default_factory=dict)


class ApplicationSubmissionProvider:
    """Separate from the readers: public listing access never implies the right to submit."""

    name = "base"

    async def submit(self, *, board: str, job_id: str, candidate: dict, resume_bytes: bytes | None, resume_name: str, answers: dict) -> SubmissionResult:  # pragma: no cover
        raise NotImplementedError


class GreenhouseSubmission(ApplicationSubmissionProvider):
    """POST /v1/boards/{token}/jobs/{id} with HTTP Basic auth (employer API key as username). Backend-only credential."""

    name = "greenhouse"

    def __init__(self, api_key: str, *, client: httpx.AsyncClient | None = None):
        self.api_key = api_key
        self._client = client

    async def submit(self, *, board, job_id, candidate, resume_bytes, resume_name, answers):
        data = {"first_name": candidate.get("first_name", ""), "last_name": candidate.get("last_name", ""), "email": candidate.get("email", "")}
        if candidate.get("phone"):
            data["phone"] = candidate["phone"]
        for k, v in (answers or {}).items():
            data[str(k)] = str(v)
        files = {"resume": (resume_name, resume_bytes, "application/pdf")} if resume_bytes else None
        client = self._client or httpx.AsyncClient(timeout=30)
        try:
            # NOT retried: a duplicate POST could create a duplicate application.
            resp = await client.post(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs/{job_id}", data=data, files=files, auth=(self.api_key, ""))
        except httpx.TimeoutException:
            return SubmissionResult("UNKNOWN", message="The request timed out. Check the employer's portal before trying again; HireCheck will not resend automatically.")
        except httpx.HTTPError:
            return SubmissionResult("FAILED", message="The job board could not be reached. Nothing was submitted.")
        finally:
            if self._client is None:
                await client.aclose()
        return _interpret_submit(resp)


class LeverSubmission(ApplicationSubmissionProvider):
    """POST /v0/postings/{site}/{id}?key=API_KEY. The key is generated by a Lever account Super Admin."""

    name = "lever"

    def __init__(self, api_key: str, *, eu: bool = False, client: httpx.AsyncClient | None = None):
        self.api_key = api_key
        self.base = "https://api.eu.lever.co/v0/postings" if eu else "https://api.lever.co/v0/postings"
        self._client = client

    async def submit(self, *, board, job_id, candidate, resume_bytes, resume_name, answers):
        data = {"name": f"{candidate.get('first_name','')} {candidate.get('last_name','')}".strip(), "email": candidate.get("email", "")}
        if candidate.get("phone"):
            data["phone"] = candidate["phone"]
        for k, v in (answers or {}).items():
            data[str(k)] = str(v)
        files = {"resume": (resume_name, resume_bytes, "application/pdf")} if resume_bytes else None
        client = self._client or httpx.AsyncClient(timeout=30)
        try:
            resp = await client.post(f"{self.base}/{board}/{job_id}", params={"key": self.api_key}, data=data, files=files)
        except httpx.TimeoutException:
            return SubmissionResult("UNKNOWN", message="The request timed out. Check the employer's portal before trying again; HireCheck will not resend automatically.")
        except httpx.HTTPError:
            return SubmissionResult("FAILED", message="The job board could not be reached. Nothing was submitted.")
        finally:
            if self._client is None:
                await client.aclose()
        return _interpret_submit(resp)


def _interpret_submit(resp: httpx.Response) -> SubmissionResult:
    try:
        body = resp.json()
    except ValueError:
        body = {}
    if resp.status_code in (200, 201):
        ext = str(body.get("applicationId") or body.get("id") or body.get("success") or "")
        return SubmissionResult("SUBMITTED", external_id=ext, message="The job board accepted the application.", http_status=resp.status_code, response={k: body[k] for k in list(body)[:6]} if isinstance(body, dict) else {})
    if resp.status_code == 429:
        return SubmissionResult("FAILED", message="The job board is rate limiting requests. Nothing was submitted.", http_status=429)
    if resp.status_code in (401, 403):
        return SubmissionResult("FAILED", message="The employer credential was rejected. Nothing was submitted.", http_status=resp.status_code)
    if resp.status_code >= 500:
        return SubmissionResult("UNKNOWN", message="The job board returned a server error. Check the employer's portal before trying again.", http_status=resp.status_code)
    msg = str(body.get("error") or body.get("message") or "The job board rejected the application.")[:300] if isinstance(body, dict) else "The job board rejected the application."
    return SubmissionResult("FAILED", message=msg, http_status=resp.status_code)
