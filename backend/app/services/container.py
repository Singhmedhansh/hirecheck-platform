"""Builds provider-backed dependencies. Tests replace `overrides` to inject fakes; nothing else changes."""
from __future__ import annotations

import logging

from ..core.database import session_scope
from ..models import ProviderEvent
from ..providers.llm.router import LLMRouter
from ..providers.search.base import DbSearchCache, SearchRouter
from .intake.safe_fetch import SafeFetcher
from .verification.domain import DnsLookup
from .verification.engine import VerifyDeps

log = logging.getLogger(__name__)

# name -> factory(user_id) | instance. Set by tests.
overrides: dict[str, object] = {}


def _sink(user_id: str | None):
    def write(ev: dict) -> None:
        try:
            with session_scope() as db:
                db.add(ProviderEvent(user_id=user_id, kind=ev["kind"], provider=ev["provider"], task=ev.get("task", ""), outcome=ev["outcome"], detail=ev.get("detail", ""), latency_ms=ev.get("latency_ms", 0)))
        except Exception:  # pragma: no cover - logging must never break a request
            log.warning("could not record provider event")

    return write


def get_router(user_id: str | None = None) -> LLMRouter:
    o = overrides.get("router")
    if o is not None:
        return o(user_id) if callable(o) else o  # type: ignore[return-value]
    return LLMRouter(event_sink=_sink(user_id))


def get_search(user_id: str | None = None) -> SearchRouter:
    o = overrides.get("search")
    if o is not None:
        return o(user_id) if callable(o) else o  # type: ignore[return-value]
    return SearchRouter(cache=DbSearchCache(), event_sink=_sink(user_id))


def get_fetcher() -> SafeFetcher:
    o = overrides.get("fetcher")
    if o is not None:
        return o() if callable(o) else o  # type: ignore[return-value]
    return SafeFetcher()


def get_dns() -> DnsLookup:
    o = overrides.get("dns")
    if o is not None:
        return o() if callable(o) else o  # type: ignore[return-value]
    return DnsLookup()


def get_ats_client():
    o = overrides.get("ats_client")
    return o() if callable(o) else o


def get_http_client():
    """Generic outbound client (Google OAuth, ATS submission). Tests inject a MockTransport-backed client."""
    o = overrides.get("http_client")
    return o() if callable(o) else o


def verify_deps(user_id: str | None = None) -> VerifyDeps:
    return VerifyDeps(fetcher=get_fetcher(), search=get_search(user_id), dns=get_dns(), ats_client=get_ats_client(), llm=get_router(user_id))


def ats_reader(provider: str, board: str):
    from ..providers.ats.base import make_reader

    return make_reader(provider, board, client=get_ats_client())
