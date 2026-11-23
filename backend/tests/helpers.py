"""Fakes shared by tests. No test needs a network connection or a paid API key."""
from __future__ import annotations

import json
from collections.abc import Callable

import httpx

from app.providers.llm.base import BaseProvider, ProviderError
from app.providers.search.base import BaseSearch, SearchResult, SearchRouter
from app.services.intake.safe_fetch import SafeFetcher
from app.services.verification.domain import DnsLookup
from app.services.verification.engine import VerifyDeps

PUBLIC_IP = "93.184.216.34"


async def nosleep(_):
    return None


async def public_resolver(host: str, port: int) -> list[str]:
    return [PUBLIC_IP]


class FakeDns(DnsLookup):
    def __init__(self, a: dict[str, list[str] | None] | None = None, mx: dict[str, bool | None] | None = None, default_a=("93.184.216.34",)):
        self.a, self.mx, self.default_a = a or {}, mx or {}, list(default_a)

    async def a_records(self, domain):
        return self.a.get(domain, self.default_a)

    async def has_mx(self, domain):
        return self.mx.get(domain, True)


def html_page(title: str, body: str = "", extra_head: str = "") -> str:
    return f"<html><head><title>{title}</title>{extra_head}</head><body><main><h1>{title}</h1>{body}</main></body></html>"


def web(routes: dict[str, tuple[int, str, str] | Callable]):
    """Build a SafeFetcher serving fixtures. Key = 'host/path-prefix'. Value = (status, content_type, body)."""

    def handler(request: httpx.Request) -> httpx.Response:
        host = request.headers.get("host", request.url.host)
        key = f"{host}{request.url.path}"
        for pat, val in routes.items():
            if key == pat or key.startswith(pat.rstrip("*")) and pat.endswith("*"):
                if callable(val):
                    return val(request)
                status, ctype, body = val
                headers = {"content-type": ctype}
                if status in (301, 302, 307, 308):
                    headers["location"] = body
                    return httpx.Response(status, headers=headers)
                return httpx.Response(status, headers=headers, content=body.encode() if isinstance(body, str) else body)
        return httpx.Response(404, headers={"content-type": "text/html"}, content=b"not found")

    return SafeFetcher(resolver=public_resolver, transport=httpx.MockTransport(handler))


class FakeSearch(BaseSearch):
    name = "fake"

    def __init__(self, results: list[SearchResult] | None = None, fail: str | None = None):
        super().__init__()
        self.results, self.fail, self.calls = results or [], fail, []

    @property
    def configured(self):
        return True

    async def search(self, query, *, limit=8):
        self.calls.append(query)
        if self.fail:
            from app.providers.search.base import SearchError

            raise SearchError(self.fail)
        return self.results


def search_router(results=None, fail=None) -> SearchRouter:
    async def nosleep(_):
        return None

    return SearchRouter({"fake": FakeSearch(results, fail)}, ["fake"], sleep=nosleep)


def no_search() -> SearchRouter:
    return SearchRouter({}, [])


def deps(fetcher=None, search=None, dns=None, ats_client=None) -> VerifyDeps:
    return VerifyDeps(fetcher=fetcher or web({}), search=search or no_search(), dns=dns or FakeDns(), ats_client=ats_client)


# ---------------- ATS fixtures ----------------
GH_JOBS = {
    "jobs": [
        {"id": 111, "title": "Backend Engineer Intern", "absolute_url": "https://boards.greenhouse.io/acme/jobs/111", "location": {"name": "Bengaluru"}, "updated_at": "2026-11-01T00:00:00Z",
         "content": "&lt;p&gt;Work on Python and FastAPI services. Requirements: Python, SQL, Docker. Nice to have: Kubernetes. Questions: talent@acme-robotics.example&lt;/p&gt;", "departments": [{"name": "Engineering"}]},
        {"id": 112, "title": "Senior Data Scientist", "absolute_url": "https://boards.greenhouse.io/acme/jobs/112", "location": {"name": "Pune"}, "content": "&lt;p&gt;5+ years of experience in Machine Learning.&lt;/p&gt;", "departments": []},
    ]
}
LEVER_POSTINGS = [
    {"id": "a1b2c3d4-0000-4000-8000-000000000001", "text": "Frontend Developer Intern", "hostedUrl": "https://jobs.lever.co/globex/a1b2c3d4-0000-4000-8000-000000000001", "applyUrl": "https://jobs.lever.co/globex/a1b2c3d4-0000-4000-8000-000000000001/apply",
     "categories": {"location": "Remote", "commitment": "Intern", "team": "Web"}, "descriptionPlain": "Build React and TypeScript interfaces. Requirements: React, JavaScript, Git.", "workplaceType": "remote", "createdAt": 1762000000000, "lists": []}
]


def ats_client(extra: Callable | None = None) -> httpx.AsyncClient:
    def handler(req: httpx.Request) -> httpx.Response:
        if extra:
            r = extra(req)
            if r is not None:
                return r
        u = str(req.url)
        if "boards-api.greenhouse.io/v1/boards/acme/jobs/111" in u:
            return httpx.Response(200, json=GH_JOBS["jobs"][0])
        if "boards-api.greenhouse.io/v1/boards/acme/jobs/999" in u:
            return httpx.Response(404, json={"error": "not found"})
        if "boards-api.greenhouse.io/v1/boards/acme/jobs" in u:
            return httpx.Response(200, json=GH_JOBS)
        if u.rstrip("/").endswith("boards-api.greenhouse.io/v1/boards/acme"):
            return httpx.Response(200, json={"name": "Acme Robotics"})
        if "api.lever.co/v0/postings/globex" in u and "mode=json" in u:
            return httpx.Response(200, json=LEVER_POSTINGS)
        if "api.lever.co/v0/postings/globex/a1b2c3d4" in u:
            return httpx.Response(200, json=LEVER_POSTINGS[0])
        return httpx.Response(404, json={})

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


# ---------------- LLM fakes ----------------
class ScriptedProvider(BaseProvider):
    """Returns scripted replies or raises scripted ProviderErrors, one per call."""

    def __init__(self, name: str, script: list, *, cloud: bool = True, configured: bool = True):
        super().__init__()
        self.name, self.is_cloud, self._cfg, self.script, self.calls = name, cloud, configured, list(script), 0

    @property
    def configured(self):
        return self._cfg

    @property
    def default_model(self):
        return "m"

    async def _complete(self, *, system, prompt, model, json_mode):
        self.calls += 1
        step = self.script.pop(0) if self.script else "{}"
        if isinstance(step, Exception):
            raise step
        return step if isinstance(step, str) else json.dumps(step)


# ---------------- email fake ----------------
class FakeEmail:
    """Records every send. `results` is a list of SendResult-like statuses consumed in order (default SENT)."""

    name = "gmail"

    def __init__(self, results=None, delay=0.0):
        self.sent, self.results, self.delay = [], list(results or []), delay

    async def send(self, msg):
        import asyncio
        from app.providers.email.base import SendResult

        if self.delay:
            await asyncio.sleep(self.delay)
        self.sent.append(msg)
        step = self.results.pop(0) if self.results else "SENT"
        if isinstance(step, SendResult):
            return step
        if step == "SENT":
            return SendResult("SENT", message_id=f"msg-{len(self.sent)}")
        return SendResult(step, error="simulated " + step.lower())
