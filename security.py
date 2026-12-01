from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import json
import re
import socket
import time
from collections import defaultdict, deque
from typing import Any
from urllib.parse import urljoin, urlparse, urlunparse

import httpx

from app.config import settings

MAX_URL_LENGTH = 2048
MAX_REDIRECT_HOPS = 5

FILENAME_SAFE_RE = re.compile(r"[^A-Za-z0-9._\-\s()]")
WHITESPACE_RE = re.compile(r"\s+")
WINDOWS_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


class SecurityError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 400, retryable: bool = False):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.retryable = retryable


def is_ip_public(ip_str: str) -> bool:
    """Return True only if IP is globally routable (not private, loopback, link-local, multicast, etc.)."""
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified:
        return False
    # Handle IPv4-mapped IPv6 addresses
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        return is_ip_public(str(ip.ipv4_mapped))
    return ip.is_global


def assert_host_is_public(hostname: str) -> None:
    """Resolve hostname and ensure every resolved address is a public IP (SSRF protection)."""
    host = hostname.strip().lower().rstrip(".")
    if not host or host in {"localhost", "localhost.localdomain"}:
        raise SecurityError("INVALID_URL", "Local or private network addresses are not permitted.")

    # If hostname is already an IP literal, reject directly (allowlist requires domain names anyway)
    try:
        ipaddress.ip_address(host)
        raise SecurityError("INVALID_URL", "Direct IP addresses are not supported. Use a supported platform URL.")
    except ValueError:
        pass

    try:
        addr_infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise SecurityError(
            "NETWORK_ERROR",
            "Could not resolve the URL hostname. Please check the link and try again.",
            status_code=502,
            retryable=True,
        ) from exc

    if not addr_infos:
        raise SecurityError("NETWORK_ERROR", "Hostname did not resolve to any address.", status_code=502, retryable=True)

    for info in addr_infos:
        ip_str = info[4][0]
        if not is_ip_public(ip_str):
            raise SecurityError("SSRF_BLOCKED", "The requested URL resolves to a restricted network address.", status_code=403)


def validate_url_syntax(raw_url: str) -> str:
    """Validate basic URL syntax, scheme, length, and strip whitespace."""
    if not raw_url or not isinstance(raw_url, str):
        raise SecurityError("INVALID_URL", "Please provide a valid URL.")

    url = raw_url.strip()
    if len(url) > MAX_URL_LENGTH:
        raise SecurityError("INVALID_URL", "The URL is too long.")

    if any(ch in url for ch in ("\r", "\n", "\t", "\x00")):
        raise SecurityError("INVALID_URL", "The URL contains invalid characters.")

    parsed = urlparse(url)
    if parsed.scheme.lower() not in {"http", "https"}:
        raise SecurityError("INVALID_URL", "Only http and https URLs are supported.")

    if not parsed.netloc or not parsed.hostname:
        raise SecurityError("INVALID_URL", "The URL is missing a valid domain name.")

    if parsed.username or parsed.password:
        raise SecurityError("INVALID_URL", "URLs with embedded credentials are not allowed.")

    if parsed.port and parsed.port not in {80, 443}:
        raise SecurityError("INVALID_URL", "Non-standard ports are not permitted.")

    # Normalize scheme and host to lowercase and drop fragment
    normalized = urlunparse((
        parsed.scheme.lower(),
        parsed.hostname.lower() + (f":{parsed.port}" if parsed.port else ""),
        parsed.path or "/",
        parsed.params,
        parsed.query,
        "",
    ))
    return normalized


async def resolve_safe_redirects(url: str, allowed_hosts_checker) -> str:
    """
    Follow HTTP redirects safely for known short-link hosts while checking SSRF
    and ensuring every hop stays on public IPs and the final host is allowlisted.
    """
    current_url = url
    async with httpx.AsyncClient(
        follow_redirects=False,
        timeout=httpx.Timeout(10.0),
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
    ) as client:
        for _ in range(MAX_REDIRECT_HOPS):
            parsed = urlparse(current_url)
            if not parsed.hostname:
                raise SecurityError("INVALID_URL", "Invalid redirect target.")
            assert_host_is_public(parsed.hostname)
            try:
                resp = await client.head(current_url)
                if resp.status_code in {405, 403}:
                    resp = await client.get(current_url, headers={"Range": "bytes=0-0"})
            except httpx.HTTPError:
                # If short-link probe fails transiently, return current URL for yt-dlp if already allowlisted
                break

            if resp.status_code in {301, 302, 303, 307, 308}:
                location = resp.headers.get("location")
                if not location:
                    break
                next_url = validate_url_syntax(urljoin(current_url, location))
                current_url = next_url
                continue
            break

    final_host = urlparse(current_url).hostname or ""
    assert_host_is_public(final_host)
    if not allowed_hosts_checker(final_host):
        raise SecurityError(
            "UNSUPPORTED_PLATFORM",
            "This link redirects to an unsupported domain. Only supported public platforms are allowed.",
        )
    return current_url


def sanitize_filename(name: str, ext: str, suffix: str = "") -> str:
    """Produce a safe, meaningful cross-platform filename without path traversal."""
    clean = FILENAME_SAFE_RE.sub("", name or "")
    clean = WHITESPACE_RE.sub(" ", clean).strip(" ._-")
    if not clean:
        clean = "mediafetch_download"
    if clean.upper() in WINDOWS_RESERVED_NAMES:
        clean = f"media_{clean}"
    if suffix:
        clean_suffix = FILENAME_SAFE_RE.sub("", suffix).strip()
        if clean_suffix:
            clean = f"{clean[:90]} ({clean_suffix})"
    else:
        clean = clean[:110]

    clean_ext = re.sub(r"[^A-Za-z0-9]", "", (ext or "mp4").lower()) or "mp4"
    return f"{clean}.{clean_ext}"


def create_download_token(payload: dict[str, Any]) -> str:
    """Create an HMAC-SHA256 signed, short-lived download token."""
    body = dict(payload)
    body["exp"] = int(time.time()) + settings.token_ttl_seconds
    raw_json = json.dumps(body, separators=(",", ":"), sort_keys=True).encode("utf-8")
    b64_payload = base64.urlsafe_b64encode(raw_json).decode("ascii").rstrip("=")
    sig = hmac.new(settings.resolved_token_secret, b64_payload.encode("ascii"), hashlib.sha256).digest()
    b64_sig = base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")
    return f"{b64_payload}.{b64_sig}"


def verify_download_token(token: str) -> dict[str, Any]:
    """Verify signature and expiration of a download token."""
    if not token or "." not in token:
        raise SecurityError("INVALID_TOKEN", "Invalid or malformed download link.", status_code=400)
    parts = token.split(".")
    if len(parts) != 2:
        raise SecurityError("INVALID_TOKEN", "Invalid or malformed download link.", status_code=400)

    b64_payload, b64_sig = parts
    expected_sig = hmac.new(settings.resolved_token_secret, b64_payload.encode("ascii"), hashlib.sha256).digest()
    expected_b64 = base64.urlsafe_b64encode(expected_sig).decode("ascii").rstrip("=")

    if not hmac.compare_digest(b64_sig, expected_b64):
        raise SecurityError("INVALID_TOKEN", "Download link signature is invalid.", status_code=403)

    padding = "=" * (-len(b64_payload) % 4)
    try:
        data = json.loads(base64.urlsafe_b64decode(b64_payload + padding).decode("utf-8"))
    except Exception as exc:
        raise SecurityError("INVALID_TOKEN", "Download link could not be decoded.", status_code=400) from exc

    exp = data.get("exp", 0)
    if time.time() > exp:
        raise SecurityError(
            "TOKEN_EXPIRED",
            "This download link has expired. Please analyze the URL again.",
            status_code=410,
            retryable=True,
        )
    return data


class SlidingWindowRateLimiter:
    """Simple per-IP sliding-window rate limiter."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, limit: int, window_seconds: int = 60) -> None:
        now = time.monotonic()
        bucket = self._buckets[key]
        cutoff = now - window_seconds
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= limit:
            raise SecurityError(
                "RATE_LIMITED",
                "Too many requests. Please wait a moment before trying again.",
                status_code=429,
                retryable=True,
            )
        bucket.append(now)


rate_limiter = SlidingWindowRateLimiter()
