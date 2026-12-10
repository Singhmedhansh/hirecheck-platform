"""SSRF-safe page fetching.

Rules: http/https only; resolve the hostname ourselves and reject anything that is not a public IP;
connect to the validated IP (so DNS cannot change between check and use); re-validate every redirect;
cap redirects, time, size and content type. LinkedIn/Indeed are never fetched.
"""
from __future__ import annotations

import asyncio
import ipaddress
import socket
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

import httpx

from ...core.config import get_settings

BLOCKED_HOSTNAMES = {
    "localhost",
    "metadata.google.internal",
    "metadata",
    "instance-data",
    "kubernetes.default.svc",
}
BLOCKED_SUFFIXES = (".localhost", ".local", ".internal", ".lan", ".home.arpa", ".intranet")

# Portals whose terms forbid automated access. We never fetch these; the user pastes the text instead.
NO_FETCH_PORTALS = ("linkedin.com", "indeed.com")

ALLOWED_TYPES = ("text/html", "application/xhtml+xml", "text/plain", "application/json", "application/pdf", "application/ld+json", "text/xml", "application/xml", "application/rdap+json")


class FetchBlocked(Exception):
    """Raised for URLs we refuse to fetch. `.user_message` is safe to show."""

    def __init__(self, user_message: str, code: str = "blocked"):
        super().__init__(user_message)
        self.user_message = user_message
        self.code = code


@dataclass
class FetchResult:
    url: str
    status: int
    content_type: str
    body: bytes
    truncated: bool = False

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")


Resolver = Callable[[str, int], Awaitable[list[str]]]


async def system_resolver(host: str, port: int) -> list[str]:
    loop = asyncio.get_running_loop()
    infos = await loop.run_in_executor(None, lambda: socket.getaddrinfo(host, port, type=socket.SOCK_STREAM))
    return list(dict.fromkeys(i[4][0] for i in infos))


def ip_is_public(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str.split("%")[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    if isinstance(ip, ipaddress.IPv6Address) and ip.sixtofour:
        ip = ip.sixtofour
    return bool(
        ip.is_global
        and not ip.is_loopback
        and not ip.is_private
        and not ip.is_link_local
        and not ip.is_multicast
        and not ip.is_reserved
        and not ip.is_unspecified
    )


def host_is_no_fetch_portal(host: str) -> bool:
    h = host.lower().rstrip(".")
    return any(h == d or h.endswith("." + d) for d in NO_FETCH_PORTALS)


def validate_url_shape(url: str) -> tuple[str, str, int]:
    """Cheap, DNS-free checks. Returns (scheme, host, port)."""
    if not url or len(url) > 2000:
        raise FetchBlocked("That link is empty or too long.", "bad_url")
    p = urlsplit(url.strip())
    if p.scheme not in ("http", "https"):
        raise FetchBlocked("Only http and https links can be checked.", "bad_scheme")
    if p.username or p.password:
        raise FetchBlocked("Links containing a username or password are not allowed.", "credentials_in_url")
    host = (p.hostname or "").lower().rstrip(".")
    if not host:
        raise FetchBlocked("That link has no website address.", "bad_url")
    if host in BLOCKED_HOSTNAMES or host.endswith(BLOCKED_SUFFIXES):
        raise FetchBlocked("That address points to a private network and cannot be fetched.", "private_host")
    if host_is_no_fetch_portal(host):
        raise FetchBlocked(
            "LinkedIn and Indeed do not allow automated access, so HireCheck will not open this link. Paste the job description text instead and keep the link as a reference.",
            "portal_blocked",
        )
    try:
        port = p.port or (443 if p.scheme == "https" else 80)
    except ValueError:
        raise FetchBlocked("That link has an invalid port.", "bad_url")
    if port not in (80, 443, 8080, 8443):
        raise FetchBlocked("That link uses an unusual port and cannot be fetched.", "bad_port")
    return p.scheme, host, port


async def resolve_public(host: str, port: int, resolver: Resolver) -> str:
    """Resolve and return ONE validated public IP; fail if any address is non-public."""
    try:
        literal = ipaddress.ip_address(host)
        ips = [str(literal)]
    except ValueError:
        try:
            ips = await resolver(host, port)
        except (socket.gaierror, OSError):
            raise FetchBlocked("That website address could not be found.", "dns_failed")
    if not ips:
        raise FetchBlocked("That website address could not be found.", "dns_failed")
    for ip in ips:
        if not ip_is_public(ip):
            raise FetchBlocked("That address points to a private network and cannot be fetched.", "private_ip")
    return ips[0]


class SafeFetcher:
    def __init__(self, *, resolver: Resolver = system_resolver, transport: httpx.AsyncBaseTransport | None = None):
        s = get_settings()
        self.resolver = resolver
        self.transport = transport
        self.timeout = s.fetch_timeout_seconds
        self.max_bytes = s.fetch_max_bytes
        self.max_redirects = s.fetch_max_redirects

    async def fetch(self, url: str, *, accept_pdf: bool = True) -> FetchResult:
        current = url.strip()
        async with httpx.AsyncClient(transport=self.transport, timeout=self.timeout, follow_redirects=False) as client:
            for hop in range(self.max_redirects + 1):
                scheme, host, port = validate_url_shape(current)
                ip = await resolve_public(host, port, self.resolver)
                parts = urlsplit(current)
                ip_host = f"[{ip}]" if ":" in ip else ip
                netloc = f"{ip_host}:{port}" if parts.port else ip_host
                target = parts._replace(netloc=netloc).geturl()
                host_header = parts.netloc.split("@")[-1]
                try:
                    host_header.encode("ascii")
                except UnicodeEncodeError:  # internationalised domain: send the punycode form on the wire
                    try:
                        host_header = host.encode("idna").decode("ascii") + (f":{parts.port}" if parts.port else "")
                    except UnicodeError:
                        raise FetchBlocked("That website address is not valid.", "bad_url")
                headers = {"Host": host_header, "User-Agent": "HireCheckBot/1.0 (+candidate verification)", "Accept": "text/html,application/json,application/pdf;q=0.8,*/*;q=0.1"}
                ext = {"sni_hostname": host_header.rsplit(":", 1)[0] if parts.port else host_header} if scheme == "https" else {}
                try:
                    async with client.stream("GET", target, headers=headers, extensions=ext) as resp:
                        if resp.status_code in (301, 302, 303, 307, 308):
                            loc = resp.headers.get("location")
                            if not loc:
                                raise FetchBlocked("The website redirected without saying where.", "bad_redirect")
                            current = urljoin(current, loc)
                            continue
                        ctype = (resp.headers.get("content-type") or "").split(";")[0].strip().lower()
                        if ctype and not any(ctype == t or ctype.startswith(t) for t in ALLOWED_TYPES):
                            raise FetchBlocked("That link does not point to a web page or document HireCheck can read.", "bad_content_type")
                        if ctype == "application/pdf" and not accept_pdf:
                            raise FetchBlocked("That link is a PDF. Download it and upload it instead.", "bad_content_type")
                        buf = bytearray()
                        truncated = False
                        async for chunk in resp.aiter_bytes():
                            buf.extend(chunk)
                            if len(buf) > self.max_bytes:
                                truncated = True
                                del buf[self.max_bytes :]
                                break
                        return FetchResult(url=current, status=resp.status_code, content_type=ctype, body=bytes(buf), truncated=truncated)
                except httpx.TimeoutException:
                    raise FetchBlocked("The website took too long to respond.", "timeout")
                except httpx.HTTPError:
                    raise FetchBlocked("The website could not be reached.", "unreachable")
            raise FetchBlocked("The link redirected too many times.", "too_many_redirects")
