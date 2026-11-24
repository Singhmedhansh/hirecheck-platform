"""Concrete LLM adapters. Endpoints follow each vendor's published HTTP API; model IDs always come from config."""
from __future__ import annotations

import httpx

from .base import BaseProvider, KeyRing, ProviderError, ProviderHealth


class OllamaProvider(BaseProvider):
    """Local model. Candidate data never leaves the machine."""

    name = "ollama"
    is_cloud = False

    def __init__(self, *, base_url: str, model: str, client: httpx.AsyncClient | None = None, timeout: float = 60.0):
        super().__init__(client=client, timeout=timeout)
        self.base_url = base_url.rstrip("/")
        self.model = model

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self.model)

    @property
    def default_model(self) -> str:
        return self.model

    async def _complete(self, *, system, prompt, model, json_mode):
        body = {
            "model": model,
            "stream": False,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            "options": {"temperature": 0.2},
        }
        if json_mode:
            body["format"] = "json"
        data = await self._post(f"{self.base_url}/api/chat", json_body=body)
        try:
            return data["message"]["content"]
        except (KeyError, TypeError) as e:
            raise ProviderError("invalid", "ollama response had no message content") from e

    async def health_check(self) -> ProviderHealth:
        if not self.configured:
            return ProviderHealth(self.name, False, None, "Set OLLAMA_MODEL to use a local model.", self.model)
        client = await self._http()
        try:
            r = await client.get(f"{self.base_url}/api/tags", timeout=3)
            return ProviderHealth(self.name, True, r.status_code == 200, "Reachable." if r.status_code == 200 else f"HTTP {r.status_code}", self.model)
        except httpx.HTTPError:
            return ProviderHealth(self.name, True, False, "Ollama is not running on this machine.", self.model)
        finally:
            if self._client is None:
                await client.aclose()


class OpenAICompatProvider(BaseProvider):
    """Groq and OpenRouter both expose the OpenAI chat-completions shape."""

    def __init__(self, *, name: str, base_url: str, api_key: str, model: str, client: httpx.AsyncClient | None = None, timeout: float = 30.0, extra_headers: dict | None = None, extra_body: dict | None = None):
        super().__init__(client=client, timeout=timeout)
        self.name = name
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key  # one key, or several separated by commas
        self.keys = KeyRing(name, api_key)
        self.model = model
        self.extra_headers = extra_headers or {}
        self.extra_body = extra_body or {}

    @property
    def configured(self) -> bool:
        return bool(self.keys and self.model)

    @property
    def default_model(self) -> str:
        return self.model

    async def _complete(self, *, system, prompt, model, json_mode):
        body: dict = {
            "model": model,
            "temperature": 0.2,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            **self.extra_body,
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}

        async def one(key: str) -> dict:
            headers = {"Authorization": f"Bearer {key}", **self.extra_headers}
            return await self._post(f"{self.base_url}/chat/completions", json_body=body, headers=headers)

        data = await self.keys.run(one)
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as e:
            raise ProviderError("invalid", f"{self.name} response had no content") from e
        if not isinstance(content, str):
            raise ProviderError("invalid", f"{self.name} returned empty content")
        return content

    async def health_check(self) -> ProviderHealth:
        if not self.keys:
            return ProviderHealth(self.name, False, None, "No platform API key set.", self.model)
        if not self.model:
            return ProviderHealth(self.name, False, None, f"Set the model name for {self.name} in the server configuration.", "")
        n = len(self.keys.keys)
        return ProviderHealth(self.name, True, None, f"Configured with {n} API key{'s' if n != 1 else ''} (not probed to avoid spending quota).", self.model)


class GeminiProvider(BaseProvider):
    name = "gemini"

    def __init__(self, *, api_key: str, model: str, client: httpx.AsyncClient | None = None, timeout: float = 30.0, base_url: str = "https://generativelanguage.googleapis.com/v1beta"):
        super().__init__(client=client, timeout=timeout)
        self.api_key = api_key  # one key, or several separated by commas
        self.keys = KeyRing("gemini", api_key)
        self.model = model
        self.base_url = base_url.rstrip("/")

    @property
    def configured(self) -> bool:
        return bool(self.keys and self.model)

    @property
    def default_model(self) -> str:
        return self.model

    async def _complete(self, *, system, prompt, model, json_mode):
        body: dict = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.2},
        }
        if json_mode:
            body["generationConfig"]["responseMimeType"] = "application/json"

        async def one(key: str) -> dict:
            return await self._post(f"{self.base_url}/models/{model}:generateContent", json_body=body, headers={"x-goog-api-key": key})

        data = await self.keys.run(one)
        try:
            parts = data["candidates"][0]["content"]["parts"]
            return "".join(p.get("text", "") for p in parts)
        except (KeyError, IndexError, TypeError) as e:
            raise ProviderError("invalid", "gemini response had no candidates (possibly blocked)") from e

    async def health_check(self) -> ProviderHealth:
        if not self.keys:
            return ProviderHealth(self.name, False, None, "No platform API key set.", self.model)
        if not self.model:
            return ProviderHealth(self.name, False, None, "Set GEMINI_MODEL in the server configuration.", "")
        n = len(self.keys.keys)
        return ProviderHealth(self.name, True, None, f"Configured with {n} API key{'s' if n != 1 else ''} (not probed to avoid spending quota).", self.model)
