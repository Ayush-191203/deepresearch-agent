"""Search + fetch with caching. Tavily if a key is set, else DuckDuckGo (keyless)."""

from __future__ import annotations

import asyncio
import json
import re
from dataclasses import asdict, dataclass
from typing import Protocol

import httpx
import structlog
from cachetools import TTLCache

from ..config import Settings, get_settings
from .filters import filter_hits

log = structlog.get_logger()
UA = "Mozilla/5.0 (compatible; DeepResearchAgent/0.1; +https://github.com/Ayush-191203/deepresearch-agent)"


@dataclass
class SearchHit:
    url: str
    title: str
    snippet: str


@dataclass
class Page:
    url: str
    title: str
    text: str
    ok: bool
    error: str = ""


class Cache:
    """In-process TTL cache; transparently uses Redis when REDIS_URL is set."""

    def __init__(self, settings: Settings):
        self._mem: TTLCache[str, str] = TTLCache(maxsize=512, ttl=6 * 3600)
        self._redis = None
        if settings.redis_url:
            try:
                import redis.asyncio as aioredis  # optional dep

                self._redis = aioredis.from_url(settings.redis_url, decode_responses=True)
            except Exception as e:  # pragma: no cover
                log.warning("redis_unavailable", error=str(e))

    async def get(self, key: str) -> str | None:
        if key in self._mem:
            return self._mem[key]
        if self._redis:
            try:
                return await self._redis.get(key)
            except Exception:  # pragma: no cover
                return None
        return None

    async def set(self, key: str, value: str) -> None:
        self._mem[key] = value
        if self._redis:
            try:
                await self._redis.set(key, value, ex=6 * 3600)
            except Exception:  # pragma: no cover
                pass


class WebTools(Protocol):
    async def search(self, query: str) -> tuple[list[SearchHit], bool]: ...
    async def _wikipedia(self, query: str, n: int) -> list[SearchHit]:
        """Keyless, reliable from any IP. Used as a fallback source, never the only intended one."""
        try:
            r = await self.http.get(
                "https://en.wikipedia.org/w/rest.php/v1/search/page", params={"q": query[:200], "limit": n}
            )
            r.raise_for_status()
            return [
                SearchHit(url=f"https://en.wikipedia.org/wiki/{p['key']}", title=p.get("title", ""),
                          snippet=re.sub(r"<[^>]+>", "", p.get("excerpt") or p.get("description") or "")[:400])
                for p in r.json().get("pages", [])
            ]
        except Exception as e:
            log.warning("wikipedia_search_failed", error=str(e)[:200])
            return []

    async def fetch(self, url: str) -> tuple[Page, bool]: ...


class LiveWebTools:
    def __init__(self, settings: Settings | None = None):
        self.s = settings or get_settings()
        self.cache = Cache(self.s)
        self.http = httpx.AsyncClient(
            timeout=httpx.Timeout(12.0, connect=6.0),
            follow_redirects=True,
            headers={"User-Agent": UA, "Accept-Language": "en"},
        )
        self._ddg_lock = asyncio.Semaphore(2)  # DDG rate-limits aggressive parallelism

    async def search(self, query: str) -> tuple[list[SearchHit], bool]:
        """Returns (hits, cache_hit)."""
        key = f"search:{'tv' if self.s.tavily_api_key else 'ddg'}:{query.lower().strip()}"
        if cached := await self.cache.get(key):
            return [SearchHit(**h) for h in json.loads(cached)], True
        n = self.s.search_results_per_query
        raw: list[SearchHit] = []
        if self.s.tavily_api_key:
            try:
                raw = await self._tavily(query, n)
            except httpx.HTTPError as e:  # out of credits / outage: degrade to keyless search
                log.warning("tavily_failed_fallback", error=str(e)[:200])
        if not raw:
            raw = await self._ddg(query, n)
        hits = filter_hits(query, raw)
        if len(hits) < 2:  # keyless engines can return junk from datacenter IPs: add Wikipedia
            hits += [h for h in filter_hits(query, await self._wikipedia(query, 4))
                     if h.url not in {x.url for x in hits}]
        if len(raw) != len(hits):
            log.info("search_filtered", query=query[:80], raw=len(raw), kept=len(hits))
        if hits:
            await self.cache.set(key, json.dumps([asdict(h) for h in hits]))
        return hits, False

    async def _tavily(self, query: str, n: int) -> list[SearchHit]:
        r = await self.http.post(
            "https://api.tavily.com/search",
            headers={"Authorization": f"Bearer {self.s.tavily_api_key}"},
            json={"api_key": self.s.tavily_api_key, "query": query, "max_results": n, "search_depth": "basic"},
        )
        r.raise_for_status()
        return [
            SearchHit(url=x["url"], title=x.get("title", ""), snippet=x.get("content", "")[:400])
            for x in r.json().get("results", [])
        ]

    async def _ddg(self, query: str, n: int) -> list[SearchHit]:
        from ddgs import DDGS  # lazy import: keeps cold start light

        def _run() -> list[dict]:
            # explicit backend order: these engines gave relevant results in testing; "auto" rotation
            # returned unrelated (incl. adult) pages from a cloud IP
            return list(DDGS().text(query, max_results=n, region="us-en", safesearch="on",
                                    backend="yahoo,google,brave,bing,duckduckgo"))

        async with self._ddg_lock:
            for attempt in range(3):
                try:
                    rows = await asyncio.to_thread(_run)
                    return [
                        SearchHit(url=x["href"], title=x.get("title", ""), snippet=x.get("body", "")[:400])
                        for x in rows
                        if x.get("href", "").startswith("http")
                    ]
                except Exception as e:
                    log.warning("ddg_search_failed", attempt=attempt, error=str(e)[:200])
                    await asyncio.sleep(1.5 * (attempt + 1))
        return []

    async def _wikipedia(self, query: str, n: int) -> list[SearchHit]:
        """Keyless, reliable from any IP. Used as a fallback source, never the only intended one."""
        try:
            r = await self.http.get(
                "https://en.wikipedia.org/w/rest.php/v1/search/page", params={"q": query[:200], "limit": n}
            )
            r.raise_for_status()
            return [
                SearchHit(url=f"https://en.wikipedia.org/wiki/{p['key']}", title=p.get("title", ""),
                          snippet=re.sub(r"<[^>]+>", "", p.get("excerpt") or p.get("description") or "")[:400])
                for p in r.json().get("pages", [])
            ]
        except Exception as e:
            log.warning("wikipedia_search_failed", error=str(e)[:200])
            return []

    async def fetch(self, url: str) -> tuple[Page, bool]:
        key = f"page:{url}"
        if cached := await self.cache.get(key):
            return Page(**json.loads(cached)), True
        try:
            r = await self.http.get(url)
            ctype = r.headers.get("content-type", "")
            if r.status_code >= 400:
                return Page(url, "", "", False, f"HTTP {r.status_code}"), False
            if "html" not in ctype and "text" not in ctype:
                return Page(url, "", "", False, f"unsupported content-type {ctype[:40]}"), False
            html = r.text[:1_500_000]
        except httpx.HTTPError as e:
            return Page(url, "", "", False, type(e).__name__), False
        text, title = await asyncio.to_thread(_extract, html, url)
        page = Page(url=url, title=title, text=text, ok=len(text) > 200,
                    error="" if len(text) > 200 else "no main content")
        if page.ok:
            await self.cache.set(key, json.dumps(asdict(page)))
        return page, False


def _extract(html: str, url: str) -> tuple[str, str]:
    import trafilatura  # lazy

    text = trafilatura.extract(html, url=url, include_comments=False, include_tables=True,
                               favor_precision=True) or ""
    meta = trafilatura.extract_metadata(html)
    return text, (meta.title if meta and meta.title else "")


_tools: WebTools | None = None


def get_tools() -> WebTools:
    global _tools
    if _tools is None:
        _tools = LiveWebTools()
    return _tools


def set_tools(tools: WebTools | None) -> None:
    global _tools
    _tools = tools
