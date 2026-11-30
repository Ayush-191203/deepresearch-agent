"""Pure text helpers: URL normalisation, quote verification, citation checks. No I/O."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

_TRACKING = re.compile(r"^(utm_|fbclid$|gclid$|mc_|ref$|ref_src$|igshid$)")


def normalize_url(url: str) -> str:
    """Canonical form used for source de-duplication."""
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower().removeprefix("www.").removeprefix("m.")
    query = urlencode(sorted((k, v) for k, v in parse_qsl(parts.query) if not _TRACKING.match(k)))
    path = re.sub(r"/+$", "", parts.path) or "/"
    return urlunsplit(("https", host, path, query, ""))


def source_id_for(url: str) -> str:
    return "s_" + hashlib.sha1(normalize_url(url).encode()).hexdigest()[:10]


def domain_of(url: str) -> str:
    return (urlsplit(url).hostname or "").lower().removeprefix("www.")


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    text = re.sub(r"[‐-―]", "-", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def quote_in_text(quote: str, text: str, min_ratio: float = 0.85) -> bool:
    """True if `quote` appears (near-)verbatim in `text`.

    Exact match after normalisation, else: the quote's 8-word shingles must mostly appear.
    This tolerates ellipses / minor whitespace differences but rejects paraphrases.
    """
    q, t = _norm(quote), _norm(text)
    if not q or len(q) < 12:
        return False
    if q in t:
        return True
    words = q.replace("...", " ").replace("…", " ").split()
    if len(words) < 8:
        return False
    shingles = [" ".join(words[i : i + 8]) for i in range(0, len(words) - 7)]
    hit = sum(1 for s in shingles if s in t)
    return hit / len(shingles) >= min_ratio


_CITE = re.compile(r"\[(\d{1,3})\]")
_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"(])")


def check_citations(markdown: str, valid: set[int]) -> tuple[str, int, float]:
    """Remove citation markers that don't map to a known source.

    Returns (clean_markdown, dropped_count, cited_sentence_ratio) where the ratio is computed
    over prose sentences (headings / bullets-without-text excluded).
    """
    dropped = 0

    def _fix(m: re.Match[str]) -> str:
        nonlocal dropped
        if int(m.group(1)) in valid:
            return m.group(0)
        dropped += 1
        return ""

    clean = _CITE.sub(_fix, markdown)
    sentences: list[str] = []
    for line in clean.splitlines():
        line = line.strip().lstrip("-*0123456789. ").strip()
        if not line or line.startswith("#") or line.startswith("|") or len(line) < 25:
            continue
        sentences += [s for s in _SENT_SPLIT.split(line) if len(s) >= 25]
    cited = sum(1 for s in sentences if _CITE.search(s))
    ratio = cited / len(sentences) if sentences else 0.0
    return clean, dropped, round(ratio, 3)
