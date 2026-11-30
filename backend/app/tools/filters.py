"""Search-hit hygiene: drop unsafe and off-topic results before anything is fetched or shown.

Keyless search engines sometimes answer datacenter IPs with unrelated pages (we saw adult sites
returned for an information-retrieval query). Two cheap, deterministic gates fix that:
  1. a blocklist for adult / piracy domains and titles,
  2. a lexical relevance gate: the hit's title+snippet+URL must share enough content words
     with the query.
"""

from __future__ import annotations

import re
from typing import Protocol, TypeVar

# substrings that only occur in adult / piracy domains or titles
_BLOCK_SUBSTR = (
    "porn",
    "xnxx",
    "xvideos",
    "xhamster",
    "redtube",
    "youporn",
    "hentai",
    "bokep",
    "onlyfans",
    "camgirl",
    "avtub",
    "123movies",
    "fmovies",
)
# short words that need word boundaries (avoid blocking "Sussex", "sexual harassment policy")
_BLOCK_WORDS = ("xxx", "sex", "nsfw", "nude", "milf", "escort", "slot88", "togel")
_BLOCK_RX = re.compile(
    "|".join(_BLOCK_SUBSTR) + "|" + "|".join(f"(?<![a-z0-9]){w}(?![a-z0-9])" for w in _BLOCK_WORDS), re.I
)

_STOP = set(
    """a an and are as at be by can do does for from has have how in into is it its of on or
    that the their this to was were what when where which who why will with within about
    versus vs between main key compared including use used using does did their them they
    more most than then there these those under over latest current specific""".split()
)


class _Hit(Protocol):
    url: str
    title: str
    snippet: str


def is_blocked(url: str, title: str = "") -> bool:
    return bool(_BLOCK_RX.search(url) or _BLOCK_RX.search(title))


def _terms(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9][a-z0-9\-]{1,}", text.lower())
    # 5-char prefixes give cheap stemming (fusion/fused, ranking/ranks)
    return {w[:5] for w in words if w not in _STOP and (len(w) > 2 or w.isdigit())}


def is_relevant(query: str, hit: _Hit) -> bool:
    q = _terms(query)
    need = 1 if len(q) <= 3 else 2
    h = _terms(f"{hit.title} {hit.snippet} {hit.url.replace('-', ' ').replace('/', ' ')}")
    return len(q & h) >= need


T = TypeVar("T", bound=_Hit)


def filter_hits(query: str, hits: list[T]) -> list[T]:
    return [
        h
        for h in hits
        if h.url.lower().startswith(("https://", "http://"))
        and not is_blocked(h.url, h.title)
        and is_relevant(query, h)
    ]
