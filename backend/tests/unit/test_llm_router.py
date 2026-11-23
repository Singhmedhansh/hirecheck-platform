import httpx
import pytest
from pydantic import BaseModel

from app.providers.llm.adapters import GeminiProvider, OllamaProvider, OpenAICompatProvider
from app.providers.llm.base import ProviderError
from app.providers.llm.router import LLMRouter
from tests.helpers import ScriptedProvider


class Out(BaseModel):
    a: int


async def nosleep(_):
    return None


def router(providers, order=None, events=None):
    return LLMRouter({p.name: p for p in providers}, order or [p.name for p in providers], sleep=nosleep, event_sink=(events.append if events is not None else None))


async def call(r, allow_cloud=True):
    return await r.generate_json(task="t", system="s", prompt="p", schema=Out, allow_cloud=allow_cloud)


async def test_first_good_provider_wins():
    r = router([ScriptedProvider("one", ['{"a": 1}']), ScriptedProvider("two", ['{"a": 2}'])])
    res = await call(r)
    assert res.value.a == 1 and res.provider == "one" and not res.degraded


async def test_timeout_retries_once_then_falls_back():
    p1 = ScriptedProvider("one", [ProviderError("timeout"), ProviderError("timeout")])
    p2 = ScriptedProvider("two", ['{"a": 2}'])
    res = await call(router([p1, p2]))
    assert p1.calls == 2  # exactly one bounded retry
    assert res.provider == "two" and any(a["provider"] == "one" for a in res.attempts)


async def test_transient_error_recovers_on_retry():
    p1 = ScriptedProvider("one", [ProviderError("server"), '{"a": 5}'])
    res = await call(router([p1]))
    assert res.value.a == 5 and p1.calls == 2


async def test_429_honours_retry_after_but_is_bounded():
    waits = []

    async def sleep(s):
        waits.append(s)

    p1 = ScriptedProvider("one", [ProviderError("rate_limited", retry_after=999), ProviderError("rate_limited")])
    p2 = ScriptedProvider("two", ['{"a": 1}'])
    r = LLMRouter({"one": p1, "two": p2}, ["one", "two"], sleep=sleep, max_retry_wait=5)
    res = await call(r)
    assert res.provider == "two"
    assert waits and max(waits) <= 5.3  # capped, with a little jitter


async def test_auth_error_is_not_retried_and_falls_through():
    p1 = ScriptedProvider("one", [ProviderError("auth")])
    p2 = ScriptedProvider("two", ['{"a": 3}'])
    res = await call(router([p1, p2]))
    assert p1.calls == 1 and res.provider == "two"


async def test_invalid_json_gets_one_repair_on_same_provider():
    p1 = ScriptedProvider("one", ["not json at all", '{"a": 7}'])
    res = await call(router([p1]))
    assert res.value.a == 7 and p1.calls == 2


async def test_schema_violation_after_repair_falls_to_next_provider():
    p1 = ScriptedProvider("one", ['{"a": "x"}', '{"a": "y"}'])
    p2 = ScriptedProvider("two", ['{"a": 9}'])
    res = await call(router([p1, p2]))
    assert p1.calls == 2 and res.provider == "two"


async def test_code_fenced_json_is_accepted():
    res = await call(router([ScriptedProvider("one", ['```json\n{"a": 4}\n```'])]))
    assert res.value.a == 4


async def test_all_providers_failing_returns_typed_degraded_result_not_exception():
    r = router([ScriptedProvider("one", [ProviderError("server")] * 2), ScriptedProvider("two", [ProviderError("auth")])])
    res = await call(r)
    assert res.degraded and res.value is None and res.reason and len(res.attempts) == 2


async def test_no_configured_provider_degrades_with_clear_reason():
    r = router([ScriptedProvider("one", [], configured=False)])
    res = await call(r)
    assert res.degraded and res.attempts == [{"provider": "one", "why": "not_configured"}]


async def test_cloud_provider_never_called_without_consent():
    cloud = ScriptedProvider("gemini", ['{"a": 1}'], cloud=True)
    local = ScriptedProvider("ollama", ['{"a": 2}'], cloud=False)
    res = await call(router([cloud, local]), allow_cloud=False)
    assert cloud.calls == 0 and res.provider == "ollama"


async def test_without_consent_and_without_local_model_uses_builtin_rules():
    cloud = ScriptedProvider("gemini", ['{"a": 1}'], cloud=True)
    res = await call(router([cloud]), allow_cloud=False)
    assert cloud.calls == 0 and res.degraded and "Cloud AI is off" in res.reason


async def test_provider_events_are_recorded_without_prompts():
    events = []
    await call(router([ScriptedProvider("one", [ProviderError("server"), ProviderError("server")]), ScriptedProvider("two", ['{"a": 1}'])], events=events))
    assert {e["provider"] for e in events} == {"one", "two"}
    assert all("prompt" not in e and "p" != e.get("detail") for e in events)


async def test_text_generation_falls_back_too():
    r = router([ScriptedProvider("one", [ProviderError("server")] * 2), ScriptedProvider("two", ["hello"])])
    res = await r.generate_text(task="t", system="s", prompt="p", allow_cloud=True)
    assert res.value == "hello" and res.provider == "two"


# ---------------- real adapters against mocked HTTP ----------------
def mock_client(fn):
    return httpx.AsyncClient(transport=httpx.MockTransport(fn))


async def test_groq_adapter_request_shape_and_parse():
    seen = {}

    def h(req):
        seen["url"], seen["auth"], seen["body"] = str(req.url), req.headers["authorization"], req.content.decode()
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"a": 1}'}}]})

    p = OpenAICompatProvider(name="groq", base_url="https://api.groq.com/openai/v1", api_key="k-test", model="some-model", client=mock_client(h))
    out = await p.generate_json(system="s", prompt="p", schema=Out)
    assert out.a == 1 and seen["url"] == "https://api.groq.com/openai/v1/chat/completions" and seen["auth"] == "Bearer k-test"
    assert '"response_format"' in seen["body"] and "some-model" in seen["body"]


async def test_gemini_adapter_uses_header_key_not_query_string():
    seen = {}

    def h(req):
        seen["url"], seen["key"] = str(req.url), req.headers.get("x-goog-api-key")
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": '{"a": 2}'}]}}]})

    p = GeminiProvider(api_key="g-test", model="m1", client=mock_client(h))
    assert (await p.generate_json(system="s", prompt="p", schema=Out)).a == 2
    assert "g-test" not in seen["url"] and seen["key"] == "g-test" and seen["url"].endswith("models/m1:generateContent")


async def test_ollama_adapter_posts_chat():
    def h(req):
        assert str(req.url) == "http://127.0.0.1:11434/api/chat"
        return httpx.Response(200, json={"message": {"content": '{"a": 3}'}})

    p = OllamaProvider(base_url="http://127.0.0.1:11434", model="llama-x", client=mock_client(h))
    assert (await p.generate_json(system="s", prompt="p", schema=Out)).a == 3


async def test_http_statuses_map_to_error_kinds():
    for status, kind in ((429, "rate_limited"), (503, "server"), (401, "auth"), (400, "invalid")):
        p = OpenAICompatProvider(name="x", base_url="https://x/v1", api_key="k", model="m", client=mock_client(lambda r, s=status: httpx.Response(s, headers={"retry-after": "2"} if s == 429 else {})))
        with pytest.raises(ProviderError) as e:
            await p.generate_text(system="s", prompt="p")
        assert e.value.kind == kind


async def test_unconfigured_adapter_refuses_and_reports_health():
    p = GeminiProvider(api_key="", model="")
    assert not p.configured
    with pytest.raises(ProviderError):
        await p.generate_text(system="s", prompt="p")
    h = await p.health_check()
    assert h.configured is False and "key" in h.detail.lower()
