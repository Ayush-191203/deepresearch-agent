"""Heuristic source credibility. Transparent rules, each contributing a visible reason."""

from __future__ import annotations

from .text import domain_of

_INSTITUTIONAL_TLDS = (".gov", ".gov.in", ".gov.uk", ".edu", ".ac.uk", ".ac.in", ".int", ".mil", ".europa.eu")
_HIGH = {
    "nature.com",
    "science.org",
    "nih.gov",
    "who.int",
    "oecd.org",
    "worldbank.org",
    "imf.org",
    "arxiv.org",
    "acm.org",
    "ieee.org",
    "nist.gov",
    "reuters.com",
    "apnews.com",
    "bbc.com",
    "bbc.co.uk",
    "ft.com",
    "economist.com",
    "nytimes.com",
    "theguardian.com",
    "rbi.org.in",
    "sebi.gov.in",
    "europa.eu",
    "eur-lex.europa.eu",
    "python.org",
    "postgresql.org",
    "openai.com",
    "anthropic.com",
    "deepmind.google",
    "ai.google.dev",
    "huggingface.co",
    "mozilla.org",
    "w3.org",
    "ietf.org",
    "aclanthology.org",
    "semanticscholar.org",
    "pubmed.ncbi.nlm.nih.gov",
    "statista.com",
    "pewresearch.org",
    "iea.org",
    "un.org",
}
_MEDIUM_PLUS = {
    "wikipedia.org",
    "github.com",
    "stackoverflow.com",
    "techcrunch.com",
    "wired.com",
    "arstechnica.com",
    "theverge.com",
    "mckinsey.com",
    "gartner.com",
    "hbr.org",
}
_LOW = {
    "quora.com",
    "pinterest.com",
    "answers.com",
    "reddit.com",
    "facebook.com",
    "tiktok.com",
    "x.com",
    "twitter.com",
    "instagram.com",
    "scribd.com",
    "coursehero.com",
}


def _matches(domain: str, names: set[str]) -> bool:
    return any(domain == n or domain.endswith("." + n) for n in names)


def score_source(url: str, title: str = "") -> tuple[float, str, list[str]]:
    d = domain_of(url)
    score, reasons = 0.5, []
    if d.endswith(_INSTITUTIONAL_TLDS):
        score += 0.3
        reasons.append("institutional domain")
    if _matches(d, _HIGH):
        score += 0.3
        reasons.append("recognised primary/academic/major-news publisher")
    elif _matches(d, _MEDIUM_PLUS):
        score += 0.1
        reasons.append("established reference site")
    if _matches(d, _LOW):
        score -= 0.3
        reasons.append("user-generated / social content")
    if url.startswith("http://"):
        score -= 0.1
        reasons.append("no HTTPS")
    if any(w in title.lower() for w in ("sponsored", "advertorial", "top 10", "best ")):
        score -= 0.1
        reasons.append("listicle/promotional title")
    score = round(min(1.0, max(0.0, score)), 2)
    label = "high" if score >= 0.75 else "low" if score < 0.45 else "medium"
    return score, label, reasons or ["no strong signals"]
