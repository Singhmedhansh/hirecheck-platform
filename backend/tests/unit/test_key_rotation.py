"""Several API keys per provider: parsing, rotation, failover and cool-down."""
import httpx
import pytest

from app.core.config import split_keys
from app.providers.llm.adapters import GeminiProvider, OpenAICompatProvider
from app.providers.llm.base import KeyRing, ProviderError


def client(fn):
    return httpx.AsyncClient(transport=httpx.MockTransport(fn))


def ok(content='{"a": 1}'):
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def test_split_keys_accepts_commas_spaces_newlines_quotes_and_drops_duplicates():
    assert split_keys("a,b") == ["a", "b"]
    assert split_keys(" a , b\n c  ") == ["a", "b", "c"]
    assert split_keys('"a","b"') == ["a", "b"]
    assert split_keys("a,a,b") == ["a", "b"]
    assert split_keys("") == [] and split_keys("  ,, ") == []


async def test_a_rejected_key_fails_over_to_the_next_key_in_the_same_request():
    seen = []

    def h(req):
        key = req.headers["authorization"].removeprefix("Bearer ")
        seen.append(key)
        return httpx.Response(401) if key == "rot1-dead" else ok()

    p = OpenAICompatProvider(name="groq-t1", base_url="https://x/v1", api_key="rot1-dead,rot1-live", model="m", client=client(h))
    assert (await p.generate_text(system="s", prompt="p")) == '{"a": 1}'
    assert "rot1-live" in seen


async def test_a_rejected_key_is_skipped_on_later_requests():
    seen = []

    def h(req):
        key = req.headers["authorization"].removeprefix("Bearer ")
        seen.append(key)
        return httpx.Response(401) if key == "rot2-dead" else ok()

    p = OpenAICompatProvider(name="groq-t2", base_url="https://x/v1", api_key="rot2-dead,rot2-live", model="m", client=client(h))
    for _ in range(4):
        await p.generate_text(system="s", prompt="p")
    assert seen.count("rot2-dead") <= 1  # tried at most once, then cooled down


async def test_rate_limited_key_rotates_but_a_server_error_does_not():
    calls = []

    def limited(req):
        key = req.headers["authorization"].removeprefix("Bearer ")
        calls.append(key)
        return httpx.Response(429, headers={"retry-after": "1"}) if key == "rot3-a" else ok()

    p = OpenAICompatProvider(name="groq-t3", base_url="https://x/v1", api_key="rot3-a,rot3-b", model="m", client=client(limited))
    await p.generate_text(system="s", prompt="p")
    assert "rot3-b" in calls

    n = []

    def boom(req):
        n.append(1)
        return httpx.Response(500)

    q = OpenAICompatProvider(name="groq-t4", base_url="https://x/v1", api_key="rot4-a,rot4-b", model="m", client=client(boom))
    with pytest.raises(ProviderError) as e:
        await q.generate_text(system="s", prompt="p")
    assert e.value.kind == "server" and len(n) == 1  # a 500 is the provider's problem, not the key's


async def test_when_every_key_is_rejected_the_error_surfaces():
    p = OpenAICompatProvider(name="groq-t5", base_url="https://x/v1", api_key="rot5-a,rot5-b", model="m", client=client(lambda r: httpx.Response(403)))
    with pytest.raises(ProviderError) as e:
        await p.generate_text(system="s", prompt="p")
    assert e.value.kind == "auth"


async def test_all_keys_cooling_are_still_tried_so_a_provider_is_never_locked_out():
    state = {"bad": True}

    def h(req):
        return httpx.Response(401) if state["bad"] else ok()

    p = OpenAICompatProvider(name="groq-t6", base_url="https://x/v1", api_key="rot6-a,rot6-b", model="m", client=client(h))
    with pytest.raises(ProviderError):
        await p.generate_text(system="s", prompt="p")
    state["bad"] = False  # the operator fixed the keys
    assert await p.generate_text(system="s", prompt="p") == '{"a": 1}'


async def test_gemini_rotates_keys_through_the_header():
    seen = []

    def h(req):
        key = req.headers["x-goog-api-key"]
        seen.append(key)
        if key == "rot7-dead":
            return httpx.Response(401)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "hi"}]}}]})

    p = GeminiProvider(api_key="rot7-dead, rot7-live", model="m", client=client(h))
    assert await p.generate_text(system="s", prompt="p") == "hi"
    assert "rot7-live" in seen


def test_configured_needs_both_a_key_and_a_model_and_health_counts_keys():
    assert not OpenAICompatProvider(name="x", base_url="https://x/v1", api_key="a,b", model="").configured
    assert not OpenAICompatProvider(name="x", base_url="https://x/v1", api_key=" , ", model="m").configured
    p = OpenAICompatProvider(name="x", base_url="https://x/v1", api_key="a,b,c", model="m")
    assert p.configured


async def test_health_reports_how_many_keys_without_revealing_them():
    p = OpenAICompatProvider(name="x", base_url="https://x/v1", api_key="secret-one,secret-two", model="m")
    h = await p.health_check()
    assert "2 API keys" in h.detail and "secret" not in h.detail


def test_empty_key_ring_is_falsy():
    assert not KeyRing("p", "") and KeyRing("p", "k")
