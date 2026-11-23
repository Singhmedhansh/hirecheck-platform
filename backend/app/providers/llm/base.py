from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Protocol, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


@dataclass
class ProviderHealth:
    name: str
    configured: bool
    available: bool | None  # None = not checked
    detail: str = ""
    model: str = ""


class ProviderError(Exception):
    """kind: timeout | rate_limited | server | auth | invalid | unavailable | not_configured"""

    def __init__(self, kind: str, message: str = "", retry_after: float | None = None):
        super().__init__(message or kind)
        self.kind = kind
        self.retry_after = retry_after

    @property
    def transient(self) -> bool:
        return self.kind in {"timeout", "rate_limited", "server", "unavailable"}


class LLMProvider(Protocol):
    name: str
    is_cloud: bool

    @property
    def configured(self) -> bool: ...

    async def generate_text(self, *, system: str, prompt: str, model: str | None = None, json_mode: bool = False) -> str: ...

    async def generate_json(self, *, system: str, prompt: str, schema: type[T], model: str | None = None) -> T: ...

    async def health_check(self) -> ProviderHealth: ...


_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.I)


def parse_json_loose(text: str) -> object:
    """Parse JSON from a model reply, tolerating code fences and leading/trailing prose."""
    t = _FENCE.sub("", text.strip())
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        start, end = t.find("{"), t.rfind("}")
        if start != -1 and end > start:
            return json.loads(t[start : end + 1])
        raise


class BaseProvider:
    name = "base"
    is_cloud = True

    def __init__(self, *, client: httpx.AsyncClient | None = None, timeout: float = 30.0):
        self._client = client
        self.timeout = timeout

    # -- subclasses implement --
    @property
    def configured(self) -> bool:  # pragma: no cover - overridden
        return False

    async def _complete(self, *, system: str, prompt: str, model: str, json_mode: bool) -> str:  # pragma: no cover
        raise NotImplementedError

    @property
    def default_model(self) -> str:  # pragma: no cover
        return ""

    # -- shared --
    async def _http(self) -> httpx.AsyncClient:
        return self._client or httpx.AsyncClient(timeout=self.timeout)

    async def _post(self, url: str, *, json_body: dict, headers: dict | None = None) -> dict:
        client = await self._http()
        owns = self._client is None
        try:
            resp = await client.post(url, json=json_body, headers=headers, timeout=self.timeout)
        except httpx.TimeoutException as e:
            raise ProviderError("timeout", f"{self.name} timed out") from e
        except httpx.HTTPError as e:
            raise ProviderError("unavailable", f"{self.name} unreachable: {type(e).__name__}") from e
        finally:
            if owns:
                await client.aclose()
        if resp.status_code == 429:
            ra = resp.headers.get("retry-after")
            try:
                ra_f = float(ra) if ra else None
            except ValueError:
                ra_f = None
            raise ProviderError("rate_limited", f"{self.name} rate limited", ra_f)
        if resp.status_code in (401, 403):
            raise ProviderError("auth", f"{self.name} rejected the credentials (HTTP {resp.status_code})")
        if resp.status_code >= 500:
            raise ProviderError("server", f"{self.name} server error (HTTP {resp.status_code})")
        if resp.status_code >= 400:
            raise ProviderError("invalid", f"{self.name} rejected the request (HTTP {resp.status_code})")
        try:
            return resp.json()
        except ValueError as e:
            raise ProviderError("invalid", f"{self.name} returned non-JSON") from e

    async def generate_text(self, *, system: str, prompt: str, model: str | None = None, json_mode: bool = False) -> str:
        if not self.configured:
            raise ProviderError("not_configured", f"{self.name} is not configured")
        return await self._complete(system=system, prompt=prompt, model=model or self.default_model, json_mode=json_mode)

    async def generate_json(self, *, system: str, prompt: str, schema: type[T], model: str | None = None) -> T:
        shape = json.dumps(schema.model_json_schema(), separators=(",", ":"))
        sys_full = f"{system}\n\nReply with ONE JSON object only, matching this JSON Schema:\n{shape}"
        raw = await self.generate_text(system=sys_full, prompt=prompt, model=model, json_mode=True)
        try:
            return schema.model_validate(parse_json_loose(raw))
        except (ValidationError, ValueError) as first:
            # One structured repair on the same provider.
            repair_prompt = (
                "Your previous reply was not valid for the required schema. Return corrected JSON only.\n"
                f"Problem: {str(first)[:400]}\nPrevious reply:\n{raw[:3000]}"
            )
            raw2 = await self.generate_text(system=sys_full, prompt=repair_prompt, model=model, json_mode=True)
            try:
                return schema.model_validate(parse_json_loose(raw2))
            except (ValidationError, ValueError) as second:
                raise ProviderError("invalid", f"{self.name} returned invalid JSON after repair: {str(second)[:200]}") from second

    async def health_check(self) -> ProviderHealth:
        return ProviderHealth(self.name, self.configured, None, "Configured." if self.configured else "Not configured.", self.default_model)


@dataclass
class LLMResult:
    """What a routed call returns: the value plus an honest account of how it was produced."""

    value: object | None
    provider: str = ""  # "" when degraded
    degraded: bool = False
    reason: str = ""
    attempts: list[dict] = field(default_factory=list)
