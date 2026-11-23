from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import random
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass, field
from datetime import timedelta
from urllib.parse import urlsplit, urlunsplit

import httpx
from sqlalchemy import delete

from ...core.config import Settings, get_settings
from ...core.database import session_scope
from ...models import SearchCache
from ...models.base import utcnow

log = logging.getLogger(__name__)


@dataclass
class SearchResult:
    title: str
    url: str
    snippet: str
    provider: str
    retrieved_at: str = ""
    # A search hit is a lead, never proof of legitimacy.
    kind: str = "search_snippet"


@dataclass
class SearchOutcome:
    results: list[SearchResult] = field(default_factory=list)
    provider: str = ""
    available: bool = True
    message: str = ""
    attempts: list[dict] = field(default_factory=list)
    cached: bool = False


class SearchError(Exception):
    def __init__(self, kind: str, message: str = "", retry_after: float | None = None):
        super().__init__(message or kind)
        self.kind = kind
        self.retry_after = retry_after

    @property
    def transient(self) -> bool:
        return self.kind in {"timeout", "rate_limited", "server", "unavailable"}


def canonical_url(url: str) -> str:
    try:
        p = urlsplit(url.strip())
        host = (p.hostname or "").lower().removeprefix("www.")
        path = re.sub(r"/+$", "", p.path)
        return urlunsplit((p.scheme.lower() or "https", host, path, "", ""))
    except ValueError:
        return url


def dedupe(results: list[SearchResult]) -> list[SearchResult]:
    seen: set[str] = set()
    seen_titles: set[str] = set()
    out = []
    for r in results:
        key = canonical_url(r.url)
        tkey = re.sub(r"\W+", " ", r.title.lower()).strip()
        host = urlsplit(key).hostname or ""
        if key in seen or (tkey and (host, tkey) in seen_titles):
            continue
        seen.add(key)
        seen_titles.add((host, tkey))
        out.append(r)
    return out


class BaseSearch:
    name = "base"

    def __init__(self, *, client: httpx.AsyncClient | None = None, timeout: float = 15.0):
        self._client = client
        self.timeout = timeout

    @property
    def configured(self) -> bool:  # pragma: no cover
        return False

    async def _request(self, method: str, url: str, **kw) -> dict:
        client = self._client or httpx.AsyncClient(timeout=self.timeout)
        try:
            resp = await client.request(method, url, timeout=self.timeout, **kw)
        except httpx.TimeoutException as e:
            raise SearchError("timeout", f"{self.name} timed out") from e
        except httpx.HTTPError as e:
            raise SearchError("unavailable", f"{self.name} unreachable") from e
        finally:
            if self._client is None:
                await client.aclose()
        if resp.status_code == 429:
            ra = resp.headers.get("retry-after")
            try:
                ra_f = float(ra) if ra else None
            except ValueError:
                ra_f = None
            raise SearchError("rate_limited", f"{self.name} rate limited (quota may be exhausted)", ra_f)
        if resp.status_code in (401, 403):
            raise SearchError("auth", f"{self.name} rejected the API key")
        if resp.status_code >= 500:
            raise SearchError("server", f"{self.name} server error")
        if resp.status_code >= 400:
            raise SearchError("invalid", f"{self.name} rejected the request (HTTP {resp.status_code})")
        try:
            return resp.json()
        except ValueError as e:
            raise SearchError("invalid", f"{self.name} returned non-JSON") from e

    async def search(self, query: str, *, limit: int = 8) -> list[SearchResult]:  # pragma: no cover
        raise NotImplementedError


class TavilySearch(BaseSearch):
    name = "tavily"

    def __init__(self, api_key: str, **kw):
        super().__init__(**kw)
        self.api_key = api_key

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    async def search(self, query: str, *, limit: int = 8) -> list[SearchResult]:
        data = await self._request(
            "POST",
            "https://api.tavily.com/search",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={"query": query, "max_results": limit, "search_depth": "basic", "include_answer": False},
        )
        now = utcnow().isoformat()
        return [
            SearchResult(title=str(r.get("title", ""))[:300], url=str(r.get("url", "")), snippet=str(r.get("content", ""))[:600], provider=self.name, retrieved_at=now)
            for r in data.get("results", [])
            if r.get("url")
        ]


class BraveSearch(BaseSearch):
    name = "brave"

    def __init__(self, api_key: str, **kw):
        super().__init__(**kw)
        self.api_key = api_key

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    async def search(self, query: str, *, limit: int = 8) -> list[SearchResult]:
        data = await self._request(
            "GET",
            "https://api.search.brave.com/res/v1/web/search",
            headers={"X-Subscription-Token": self.api_key, "Accept": "application/json"},
            params={"q": query, "count": min(limit, 20)},
        )
        now = utcnow().isoformat()
        rows = (data.get("web") or {}).get("results") or []
        return [
            SearchResult(title=str(r.get("title", ""))[:300], url=str(r.get("url", "")), snippet=re.sub(r"<[^>]+>", "", str(r.get("description", "")))[:600], provider=self.name, retrieved_at=now)
            for r in rows
            if r.get("url")
        ]


class DbSearchCache:
    def get(self, key: str) -> tuple[str, list[dict]] | None:
        with session_scope() as db:
            row = db.get(SearchCache, key)
            if row is None:
                return None
            exp = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=utcnow().tzinfo)
            if exp < utcnow():
                return None
            return row.provider, list(row.response)

    def set(self, key: str, provider: str, results: list[SearchResult], ttl_seconds: int) -> None:
        with session_scope() as db:
            db.execute(delete(SearchCache).where(SearchCache.expires_at < utcnow()))
            db.merge(SearchCache(key=key, provider=provider, response=[asdict(r) for r in results], expires_at=utcnow() + timedelta(seconds=ttl_seconds)))


class SearchRouter:
    def __init__(
        self,
        providers: dict[str, BaseSearch] | None = None,
        order: list[str] | None = None,
        *,
        cache=None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        event_sink: Callable[[dict], None] | None = None,
        cache_seconds: int | None = None,
    ):
        s = get_settings()
        self.providers = providers if providers is not None else build_search_providers(s)
        self.order = order if order is not None else s.search_order
        self.cache = cache
        self._sleep = sleep
        self._sink = event_sink
        self.cache_seconds = cache_seconds if cache_seconds is not None else s.search_cache_seconds

    def _emit(self, provider, outcome, detail="", started=None):
        if self._sink:
            self._sink({"kind": "search", "provider": provider, "task": "search", "outcome": outcome, "detail": detail[:300], "latency_ms": int((time.monotonic() - started) * 1000) if started else 0})

    @property
    def any_configured(self) -> bool:
        return any(self.providers[n].configured for n in self.order if n in self.providers)

    async def search(self, query: str, *, limit: int = 8) -> SearchOutcome:
        configured = [self.providers[n] for n in self.order if n in self.providers and self.providers[n].configured]
        if not configured:
            return SearchOutcome(
                available=False,
                message="No search provider is configured on this server, so web search was skipped. Add a job link or paste the job text, or use employer job boards.",
            )
        key = hashlib.sha256(json.dumps([self.order, query.strip().lower(), limit]).encode()).hexdigest()
        if self.cache:
            hit = self.cache.get(key)
            if hit:
                prov, rows = hit
                return SearchOutcome(results=[SearchResult(**r) for r in rows], provider=prov, cached=True)
        attempts: list[dict] = []
        for p in configured:
            started = time.monotonic()
            for attempt in range(2):
                try:
                    results = dedupe(await p.search(query, limit=limit))
                    self._emit(p.name, "ok", "", started)
                    if self.cache:
                        self.cache.set(key, p.name, results, self.cache_seconds)
                    return SearchOutcome(results=results, provider=p.name, attempts=attempts)
                except SearchError as e:
                    if e.transient and attempt == 0:
                        wait = min(e.retry_after if e.retry_after is not None else 0.5, 5.0) + random.uniform(0, 0.25)
                        await self._sleep(wait)
                        continue
                    attempts.append({"provider": p.name, "why": e.kind, "detail": str(e)[:200]})
                    self._emit(p.name, "fallback", f"{e.kind}: {e}", started)
                    break
        return SearchOutcome(
            available=False,
            attempts=attempts,
            message="Search providers failed or their quota is exhausted, so web search results are partial. Employer job boards and manual entry still work.",
        )


def build_search_providers(s: Settings | None = None, client=None) -> dict[str, BaseSearch]:
    s = s or get_settings()
    return {
        "tavily": TavilySearch(s.tavily_api_key, client=client),
        "brave": BraveSearch(s.brave_search_api_key, client=client),
    }
