"""SSRF protection for fetching URLs that came from search results (i.e. attacker-influenced).

Rules: http(s) only, default ports only, and the host must resolve exclusively to public
addresses — no loopback, private, link-local (cloud metadata 169.254.169.254), multicast,
reserved or unspecified ranges. Redirects are followed manually so every hop is re-checked.
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from urllib.parse import urlsplit


class UnsafeURL(ValueError):
    pass


def _public(ip: str) -> bool:
    a = ipaddress.ip_address(ip)
    if isinstance(a, ipaddress.IPv6Address) and a.ipv4_mapped:
        a = a.ipv4_mapped
    return a.is_global and not (a.is_multicast or a.is_reserved or a.is_link_local or a.is_loopback or a.is_private)


def check_url_syntax(url: str) -> tuple[str, int]:
    """Validate scheme/host/port without DNS. Returns (host, port)."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise UnsafeURL(f"scheme not allowed: {parts.scheme!r}")
    host = parts.hostname
    if not host:
        raise UnsafeURL("missing host")
    if parts.username or parts.password:
        raise UnsafeURL("credentials in URL")
    port = parts.port or (443 if parts.scheme == "https" else 80)
    if port not in (80, 443):
        raise UnsafeURL(f"port not allowed: {port}")
    if host.lower() in ("localhost",) or host.lower().endswith((".localhost", ".local", ".internal")):
        raise UnsafeURL("local hostname")
    try:  # literal IPs are checked directly
        if not _public(host):
            raise UnsafeURL(f"non-public address {host}")
    except ValueError as e:
        if isinstance(e, UnsafeURL):
            raise
    return host, port


async def assert_public_url(url: str) -> None:
    """Raise UnsafeURL unless every address the host resolves to is public."""
    host, port = check_url_syntax(url)
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as e:
        raise UnsafeURL(f"cannot resolve {host}") from e
    addrs = {i[4][0] for i in infos}
    if not addrs or not all(_public(a) for a in addrs):
        raise UnsafeURL(f"{host} resolves to a non-public address")
