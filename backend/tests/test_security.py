"""Regression tests for the security review findings (SSRF, rate-limit spoofing, restart recovery)."""

import socket

import pytest
from starlette.requests import Request

from app.main import RateLimiter, client_ip
from app.store import RunStore
from app.tools import netguard
from app.tools.filters import filter_hits
from app.tools.netguard import UnsafeURL, assert_public_url, check_url_syntax
from app.tools.web import SearchHit


@pytest.mark.parametrize(
    "url",
    [
        "http://169.254.169.254/latest/meta-data/",  # cloud metadata
        "http://127.0.0.1/admin",
        "http://[::1]/",
        "http://10.0.0.5/",
        "http://192.168.1.1/",
        "http://localhost/",
        "http://api.internal/",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "ftp://example.com/x",
        "http://example.com:8080/",
        "http://user:pw@example.com/",
    ],
)
def test_unsafe_urls_rejected_without_dns(url):
    with pytest.raises(UnsafeURL):
        check_url_syntax(url)


def test_public_url_syntax_ok():
    assert check_url_syntax("https://www.nist.gov/ai")[0] == "www.nist.gov"


async def test_dns_rebinding_to_private_ip_is_blocked(monkeypatch):
    async def fake_getaddrinfo(self, host, port, **kw):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.1.2.3", port))]

    monkeypatch.setattr("asyncio.base_events.BaseEventLoop.getaddrinfo", fake_getaddrinfo)
    with pytest.raises(UnsafeURL):
        await assert_public_url("https://evil.example.com/")


async def test_public_resolution_passes(monkeypatch):
    async def fake_getaddrinfo(self, host, port, **kw):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]

    monkeypatch.setattr("asyncio.base_events.BaseEventLoop.getaddrinfo", fake_getaddrinfo)
    await assert_public_url("https://example.com/")


def test_ipv4_mapped_ipv6_private_is_not_public():
    assert not netguard._public("::ffff:127.0.0.1")


def test_search_hits_must_be_http():
    hits = [SearchHit("javascript:alert(1)//rank fusion", "Reciprocal rank fusion", "rrf")]
    assert filter_hits("reciprocal rank fusion", hits) == []


def _req(headers: dict[str, str]) -> Request:
    return Request(
        {
            "type": "http",
            "headers": [(k.encode(), v.encode()) for k, v in headers.items()],
            "client": ("10.0.0.1", 1234),
        }
    )


def test_client_ip_uses_proxy_appended_entry_not_client_supplied():
    # client sends a fake XFF; Render's proxy appends the real address last
    assert client_ip(_req({"x-forwarded-for": "1.2.3.4, 203.0.113.7"})) == "203.0.113.7"
    assert client_ip(_req({})) == "10.0.0.1"


def test_rate_limiter_records_only_accepted_requests(monkeypatch):
    from app import main

    monkeypatch.setattr(main.settings, "runs_per_ip_per_hour", 2)
    rl = RateLimiter()
    rl.check("a")
    rl.check("a")
    for _ in range(5):
        with pytest.raises(main.HTTPException):
            rl.check("a")
    assert len(rl.by_ip["a"]) == 2


async def test_interrupted_runs_are_failed_after_restart(tmp_path):
    from app.models import RunDetail, RunStatus

    path = str(tmp_path / "runs.sqlite")
    s = RunStore(path)
    await s.open()
    ts = "2026-01-01T00:00:00+00:00"
    await s.save(RunDetail(id="r1", question="q" * 12, status=RunStatus.researching, created_at=ts, updated_at=ts))
    await s.close()
    s2 = RunStore(path)
    await s2.open()  # simulated restart
    d = await s2.get("r1")
    assert d.status == RunStatus.failed and "restarted" in (d.error or "")
    await s2.close()
