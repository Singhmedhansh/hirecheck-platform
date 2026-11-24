"""LLM provider router: configured order, consent gate, bounded retry, repair, fallback, honest degradation."""
from __future__ import annotations

import asyncio
import logging
import random
import time
from collections.abc import Awaitable, Callable
from typing import TypeVar

from pydantic import BaseModel

from ...core.config import Settings, get_settings
from .adapters import GeminiProvider, OllamaProvider, OpenAICompatProvider
from .base import LLMProvider, LLMResult, ProviderError, ProviderHealth

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

EventSink = Callable[[dict], None]


def build_providers(s: Settings | None = None, client=None) -> dict[str, LLMProvider]:
    s = s or get_settings()
    return {
        "ollama": OllamaProvider(base_url=s.ollama_base_url, model=s.ollama_model, client=client, timeout=max(s.llm_timeout_seconds, 60)),
        "gemini": GeminiProvider(api_key=s.gemini_api_key, model=s.gemini_model, client=client, timeout=s.llm_timeout_seconds),
        "groq": OpenAICompatProvider(name="groq", base_url="https://api.groq.com/openai/v1", api_key=s.groq_api_key, model=s.groq_model, client=client, timeout=s.llm_timeout_seconds),
        "openrouter": OpenAICompatProvider(name="openrouter", base_url="https://openrouter.ai/api/v1", api_key=s.openrouter_api_key, model=s.openrouter_model, client=client, timeout=s.llm_timeout_seconds, extra_headers={"X-Title": "HireCheck"}),
    }


class LLMRouter:
    def __init__(
        self,
        providers: dict[str, LLMProvider] | None = None,
        order: list[str] | None = None,
        *,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        event_sink: EventSink | None = None,
        max_retry_wait: float = 5.0,
    ):
        s = get_settings()
        self.providers = providers if providers is not None else build_providers(s)
        self.order = order if order is not None else s.llm_order
        self._sleep = sleep
        self._sink = event_sink
        self.max_retry_wait = max_retry_wait

    def _emit(self, provider: str, task: str, outcome: str, detail: str = "", started: float | None = None) -> None:
        if self._sink:
            try:
                self._sink({"kind": "llm", "provider": provider, "task": task, "outcome": outcome, "detail": detail[:300], "latency_ms": int((time.monotonic() - started) * 1000) if started else 0})
            except Exception:  # pragma: no cover
                log.warning("event sink failed")

    async def _backoff(self, err: ProviderError, attempt: int) -> None:
        base = err.retry_after if err.retry_after is not None else 0.5 * (2**attempt)
        wait = min(base, self.max_retry_wait) + random.uniform(0, 0.25)
        await self._sleep(wait)

    async def _call(self, provider: LLMProvider, fn_name: str, task: str, **kwargs):
        """Run one provider call with ONE bounded retry for transient errors."""
        started = time.monotonic()
        try:
            return await getattr(provider, fn_name)(**kwargs)
        except ProviderError as first:
            if not first.transient:
                raise
            self._emit(provider.name, task, "retry", f"{first.kind}: {first}", started)
            await self._backoff(first, 0)
            return await getattr(provider, fn_name)(**kwargs)

    def _eligible(self, allow_cloud: bool) -> tuple[list[LLMProvider], list[dict]]:
        chosen, skipped = [], []
        for name in self.order:
            p = self.providers.get(name)
            if p is None:
                continue
            if not p.configured:
                skipped.append({"provider": name, "why": "not_configured"})
            elif p.is_cloud and not allow_cloud:
                skipped.append({"provider": name, "why": "cloud_not_permitted_for_this_data"})
            else:
                chosen.append(p)
        return chosen, skipped

    async def generate_json(
        self, *, task: str, system: str, prompt: str, schema: type[T], allow_cloud: bool, model: str | None = None
    ) -> LLMResult:
        """`allow_cloud` must already reflect the platform switch AND the user's consent for this data category."""
        providers, skipped = self._eligible(allow_cloud)
        attempts: list[dict] = list(skipped)
        for p in providers:
            started = time.monotonic()
            try:
                value = await self._call(p, "generate_json", task, system=system, prompt=prompt, schema=schema, model=model)
                self._emit(p.name, task, "ok", "", started)
                return LLMResult(value=value, provider=p.name, model=model or getattr(p, "default_model", ""), attempts=attempts)
            except ProviderError as e:
                attempts.append({"provider": p.name, "why": e.kind, "detail": str(e)[:200]})
                self._emit(p.name, task, "fallback" if e.kind != "auth" else "error", f"{e.kind}: {e}", started)
        reason = "No AI provider is available for this request; used the built-in rules instead."
        if skipped and all(a.get("why") == "cloud_not_permitted_for_this_data" for a in skipped) and not providers:
            reason = "Cloud AI is off for personal data, so the built-in rules were used."
        elif not providers and not attempts:
            reason = "No AI provider is configured; used the built-in rules."
        return LLMResult(value=None, degraded=True, reason=reason, attempts=attempts)

    async def generate_text(self, *, task: str, system: str, prompt: str, allow_cloud: bool, model: str | None = None) -> LLMResult:
        providers, skipped = self._eligible(allow_cloud)
        attempts: list[dict] = list(skipped)
        for p in providers:
            started = time.monotonic()
            try:
                value = await self._call(p, "generate_text", task, system=system, prompt=prompt, model=model)
                self._emit(p.name, task, "ok", "", started)
                return LLMResult(value=value, provider=p.name, attempts=attempts)
            except ProviderError as e:
                attempts.append({"provider": p.name, "why": e.kind, "detail": str(e)[:200]})
                self._emit(p.name, task, "fallback", f"{e.kind}: {e}", started)
        return LLMResult(value=None, degraded=True, reason="No AI provider produced a result; used the built-in templates.", attempts=attempts)

    async def health(self) -> list[ProviderHealth]:
        out = []
        for name in self.order:
            p = self.providers.get(name)
            if p:
                out.append(await p.health_check())
        return out


def default_router(event_sink: EventSink | None = None) -> LLMRouter:
    return LLMRouter(event_sink=event_sink)
