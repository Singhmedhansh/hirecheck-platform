"""Web search through Gemini's Google Search grounding (used when Tavily and Brave are not configured)."""
import httpx
import pytest

from app.providers.search.base import GeminiGroundedSearch, SearchError, SearchRouter

REDIRECT = "https://vertexaisearch.cloud.google.com/grounding-api-redirect/"


def grounded_reply(n=2):
    return {
        "candidates": [{
            "content": {"parts": [{"text": "summary"}]},
            "groundingMetadata": {
                "groundingChunks": [{"web": {"uri": f"{REDIRECT}ID{i}", "title": t}} for i, t in enumerate(["razorpay.com", "scamreports.example"][:n])],
                "groundingSupports": [
                    {"segment": {"text": "Razorpay lists a Software Engineer Intern role on its careers page."}, "groundingChunkIndices": [0]},
                    {"segment": {"text": "Users report a fake Razorpay internship scam."}, "groundingChunkIndices": [1, 0]},
                ],
            },
        }]
    }


def make(handler, keys="gs-key-1", model="gemini-test"):
    return GeminiGroundedSearch(keys, model, client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))


def test_needs_a_key_and_a_model():
    assert not GeminiGroundedSearch("", "m").configured
    assert not GeminiGroundedSearch("k", "").configured
    assert GeminiGroundedSearch("k", "m").configured


async def test_results_use_the_real_page_address_the_title_and_the_supported_sentences():
    seen = []

    def h(req):
        seen.append((req.method, str(req.url)))
        if req.method == "POST":
            assert req.headers["x-goog-api-key"] == "gs-key-1" and "gs-key-1" not in str(req.url)
            assert b"google_search" in req.content
            return httpx.Response(200, json=grounded_reply())
        real = {"ID0": "https://razorpay.com/jobs/software-engineer-intern", "ID1": "https://scamreports.example/razorpay"}[str(req.url).rsplit("/", 1)[1]]
        return httpx.Response(302, headers={"location": real})

    res = await make(h).search("razorpay intern", limit=8)
    assert [r.url for r in res] == ["https://razorpay.com/jobs/software-engineer-intern", "https://scamreports.example/razorpay"]
    assert [r.title for r in res] == ["razorpay.com", "scamreports.example"]
    assert "careers page" in res[0].snippet and "fake Razorpay" in res[0].snippet  # chunk 0 is cited by both sentences
    assert "fake" in res[1].snippet and all(r.provider == "gemini" for r in res)
    # the only requests made were the model call and Google's own redirect links, never the pages themselves
    assert all(u.startswith(("https://generativelanguage.googleapis.com", REDIRECT)) for _, u in seen)


async def test_a_redirect_that_cannot_be_read_falls_back_to_the_site_named_in_the_title():
    def h(req):
        if req.method == "POST":
            return httpx.Response(200, json=grounded_reply(1))
        raise httpx.ConnectError("down")

    res = await make(h).search("q")
    assert [r.url for r in res] == ["https://razorpay.com"]


async def test_a_non_google_link_is_never_requested():
    reply = grounded_reply(1)
    reply["candidates"][0]["groundingMetadata"]["groundingChunks"][0]["web"]["uri"] = "http://169.254.169.254/latest/meta-data"

    def h(req):
        assert req.method == "POST", f"must not request {req.url}"
        return httpx.Response(200, json=reply)

    res = await make(h).search("q")
    assert res[0].url == "http://169.254.169.254/latest/meta-data"  # passed through as data; it is never fetched here


async def test_no_grounding_metadata_gives_no_results_rather_than_an_error():
    res = await make(lambda r: httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "I do not know"}]}}]})).search("q")
    assert res == []


async def test_a_rejected_key_fails_over_to_the_next_key():
    seen = []

    def h(req):
        if req.method == "POST":
            seen.append(req.headers["x-goog-api-key"])
            return httpx.Response(403) if req.headers["x-goog-api-key"] == "gs-dead" else httpx.Response(200, json=grounded_reply(1))
        return httpx.Response(302, headers={"location": "https://razorpay.com/x"})

    res = await make(h, keys="gs-dead,gs-live").search("q")
    assert res and "gs-live" in seen


async def test_exhausted_quota_is_a_search_error_the_router_turns_into_unknown_not_failure():
    p = make(lambda r: httpx.Response(429))

    with pytest.raises(SearchError) as e:
        await p.search("q")
    assert e.value.kind == "rate_limited"

    async def nosleep(_):
        return None

    out = await SearchRouter({"gemini": p}, ["gemini"], sleep=nosleep).search("q")
    assert out.available is False and out.results == [] and "allowance is used up" in out.message and "resets daily" in out.message

    # any other failure keeps the general message
    out2 = await SearchRouter({"gemini": make(lambda r: httpx.Response(500))}, ["gemini"], sleep=nosleep).search("q")
    assert out2.available is False and "failed" in out2.message
