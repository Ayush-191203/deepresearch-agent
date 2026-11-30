"""Regression tests built from a real failure: on Render, keyless search returned these
results for a Reciprocal Rank Fusion query. None of them may reach the agent or the UI."""

from app.tools.filters import filter_hits, is_blocked, is_relevant
from app.tools.web import SearchHit

Q = "What is the mathematical definition and formula of Reciprocal Rank Fusion (RRF)?"

JUNK = [
    SearchHit("https://www.linkedin.com/jobs/millwright-wawa-1-billion-members-location-jobs", "Millwright jobs", ""),
    SearchHit("https://ubcmillwrights.org/members/", "Members | UBC Millwrights", "Join the union"),
    SearchHit("https://www.indo18.com/category/video-indonesia/", "Video Indonesia", ""),
    SearchHit("https://theporndude.com/id/top-amateur-porn-sites", "Top amateur sites", ""),
    SearchHit("https://www.xnxx.com/todays-selection/", "Today's selection", ""),
    SearchHit("https://xhamster.com/", "xHamster", ""),
    SearchHit("https://kingbokep.tv/", "King", ""),
    SearchHit("https://techcrunch.com/2026/11/29/rocket-an-indian-rival", "Rocket, an Indian rival to Lovable", ""),
]
GOOD = [
    SearchHit(
        "https://redis.io/blog/reciprocal-rank-fusion/",
        "Reciprocal Rank Fusion: How Hybrid Search Really Works",
        "RRF combines rankings from multiple retrievers using 1/(k+rank).",
    ),
    SearchHit(
        "https://medium.com/@x/mathematical-intuition-behind-reciprocal-rank-fusion",
        "RRF explained in 4 mins",
        "The formula sums the reciprocal of each document's rank.",
    ),
    SearchHit(
        "https://plg.uwaterloo.ca/~gvcormac/cormacksigir09-rrf.pdf",
        "Reciprocal Rank Fusion vs Condorcet",
        "Cormack, Clarke, Buettcher. SIGIR 2009.",
    ),
]


def test_live_junk_is_removed_and_relevant_hits_kept():
    assert filter_hits(Q, JUNK) == []
    assert filter_hits(Q, GOOD) == GOOD


def test_blocklist_checks_url_and_title():
    assert is_blocked("https://example.com/x", "Hot XXX videos")
    assert not is_blocked("https://www.sussex.ac.uk/policy", "Sexual harassment policy - University of Sussex")
    assert is_blocked("https://m-xnxx.com/en/")
    assert not is_blocked("https://www.nist.gov/cyberframework", "NIST Cybersecurity Framework")


def test_relevance_short_query_needs_one_term():
    assert is_relevant("DORA regulation", SearchHit("https://eur-lex.europa.eu/eli/reg/2022/2554", "DORA", ""))
