import httpx
import pytest

from app.services.intake.safe_fetch import FetchBlocked, SafeFetcher, ip_is_public, validate_url_shape
from tests.helpers import PUBLIC_IP, public_resolver, web


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost/admin",
        "http://localhost:8080/",
        "http://127.0.0.1/",
        "http://[::1]/",
        "http://10.0.0.5/",
        "http://192.168.1.10/",
        "http://172.16.4.4/",
        "http://169.254.169.254/latest/meta-data/",
        "http://metadata.google.internal/computeMetadata/v1/",
        "http://[fe80::1]/",
        "http://[fc00::1]/",
        "http://printer.local/",
        "http://db.internal/",
    ],
)
async def test_private_targets_are_blocked(url):
    with pytest.raises(FetchBlocked):
        await SafeFetcher(resolver=public_resolver).fetch(url)


@pytest.mark.parametrize("url", ["file:///etc/passwd", "ftp://example.com/x", "gopher://x", "javascript:alert(1)", "data:text/html,hi", "//example.com"])
async def test_non_http_schemes_blocked(url):
    with pytest.raises(FetchBlocked):
        await SafeFetcher(resolver=public_resolver).fetch(url)


async def test_credentials_in_url_blocked():
    with pytest.raises(FetchBlocked):
        await SafeFetcher(resolver=public_resolver).fetch("http://user:pass@example.com/")


async def test_unusual_port_blocked():
    with pytest.raises(FetchBlocked):
        await SafeFetcher(resolver=public_resolver).fetch("http://example.com:22/")


@pytest.mark.parametrize("url", ["https://www.linkedin.com/jobs/view/123", "https://in.indeed.com/viewjob?jk=1", "https://uk.linkedin.com/x"])
async def test_linkedin_and_indeed_are_never_fetched(url):
    with pytest.raises(FetchBlocked) as e:
        await SafeFetcher(resolver=public_resolver).fetch(url)
    assert e.value.code == "portal_blocked"
    assert "paste" in e.value.user_message.lower()


async def test_hostname_resolving_to_private_ip_blocked():
    async def evil(host, port):
        return ["10.1.2.3"]

    with pytest.raises(FetchBlocked) as e:
        await SafeFetcher(resolver=evil).fetch("http://innocent.example.com/")
    assert e.value.code == "private_ip"


async def test_any_private_address_among_several_blocks():
    async def mixed(host, port):
        return ["93.184.216.34", "127.0.0.1"]

    with pytest.raises(FetchBlocked):
        await SafeFetcher(resolver=mixed).fetch("http://mixed.example.com/")


async def test_redirect_from_public_to_private_is_blocked():
    f = web({"good.example.com/start": (302, "text/html", "http://127.0.0.1/secret")})
    with pytest.raises(FetchBlocked):
        await f.fetch("http://good.example.com/start")


async def test_redirect_to_metadata_hostname_blocked():
    f = web({"good.example.com/start": (302, "text/html", "http://169.254.169.254/latest/")})
    with pytest.raises(FetchBlocked):
        await f.fetch("http://good.example.com/start")


async def test_redirect_dns_rebinding_second_hop_resolves_private():
    calls = {"n": 0}

    async def resolver(host, port):
        calls["n"] += 1
        return [PUBLIC_IP] if host == "first.example.com" else ["192.168.0.9"]

    def handler(req):
        return httpx.Response(302, headers={"location": "http://second.example.com/x"})

    f = SafeFetcher(resolver=resolver, transport=httpx.MockTransport(handler))
    with pytest.raises(FetchBlocked) as e:
        await f.fetch("http://first.example.com/")
    assert e.value.code == "private_ip"


async def test_too_many_redirects():
    f = web({"loop.example.com/*": (302, "text/html", "http://loop.example.com/again")})
    with pytest.raises(FetchBlocked) as e:
        await f.fetch("http://loop.example.com/a")
    assert e.value.code == "too_many_redirects"


async def test_public_page_fetches_and_connects_to_validated_ip():
    seen = {}

    def handler(req):
        seen["url_host"], seen["host_header"] = req.url.host, req.headers["host"]
        return httpx.Response(200, headers={"content-type": "text/html; charset=utf-8"}, content=b"<html>ok</html>")

    f = SafeFetcher(resolver=public_resolver, transport=httpx.MockTransport(handler))
    res = await f.fetch("https://careers.example.com/jobs")
    assert res.status == 200 and "ok" in res.text
    assert seen["url_host"] == PUBLIC_IP  # connected to the IP we validated, not re-resolved
    assert seen["host_header"] == "careers.example.com"


async def test_executable_and_archive_content_rejected():
    for ctype in ("application/x-msdownload", "application/zip", "application/octet-stream", "image/png"):
        f = web({"dl.example.com/f": (200, ctype, "MZ...")})
        with pytest.raises(FetchBlocked) as e:
            await f.fetch("http://dl.example.com/f")
        assert e.value.code == "bad_content_type"


async def test_response_size_is_capped():
    big = "a" * 3_000_000
    f = web({"big.example.com/x": (200, "text/plain", big)})
    res = await f.fetch("http://big.example.com/x")
    assert res.truncated and len(res.body) <= 1_500_000


async def test_timeout_is_reported_not_raised_raw():
    def handler(req):
        raise httpx.ReadTimeout("slow", request=req)

    f = SafeFetcher(resolver=public_resolver, transport=httpx.MockTransport(handler))
    with pytest.raises(FetchBlocked) as e:
        await f.fetch("http://slow.example.com/")
    assert e.value.code == "timeout"


def test_ip_public_classification():
    assert ip_is_public("93.184.216.34") and ip_is_public("8.8.8.8")
    for bad in ("127.0.0.1", "10.0.0.1", "172.20.1.1", "192.168.0.1", "169.254.1.1", "100.64.0.1", "0.0.0.0", "::1", "fe80::1", "fc00::1", "::ffff:127.0.0.1", "224.0.0.1", "240.0.0.1"):
        assert not ip_is_public(bad), bad


def test_shape_validation_returns_parts():
    assert validate_url_shape("https://example.com/a") == ("https", "example.com", 443)
