"""Graph nodes. Each emits typed progress events through LangGraph's custom stream writer."""

from __future__ import annotations

import asyncio
import time
from datetime import date
from typing import Any

import structlog
from langgraph.config import get_stream_writer
from langgraph.types import Send, interrupt

from ..config import get_settings
from ..llm import get_llm
from ..models import (
    Evidence,
    Extraction,
    Plan,
    Report,
    ReportSource,
    Requeries,
    Source,
    SubQuestion,
    Verification,
)
from ..tools.credibility import score_source
from ..tools.guards import sanitize, wrap
from ..tools.text import check_citations, domain_of, normalize_url, quote_in_text, source_id_for
from ..tools.web import get_tools
from . import prompts
from .state import ResearchState, WorkerInput, total_tokens

log = structlog.get_logger()


def _emit(type_: str, node: str, **data: Any) -> None:
    try:
        get_stream_writer()({"type": type_, "node": node, "data": data})
    except Exception:  # outside a graph run (unit tests)
        pass


def _usage_event(node: str, usage: dict) -> None:
    _emit("usage", node, **usage)


# ---------------------------------------------------------------- planner
async def planner(state: ResearchState) -> dict:
    s = get_settings()
    _emit("node_start", "planner")
    plan, usage = await get_llm().complete_json(
        prompts.PLANNER.format(today=date.today().isoformat(), min_q=3, max_q=min(5, s.max_subquestions)),
        f"Research question: {state['question']}",
        Plan,
    )
    sqs = _normalise_plan(plan.subquestions, s.max_subquestions)
    u = usage.model_dump()
    _usage_event("planner", u)
    _emit("node_end", "planner", subquestions=len(sqs))
    return {"plan": sqs, "usage": u, "loop": 0}


def _normalise_plan(sqs: list[SubQuestion], cap: int) -> list[dict]:
    out, seen = [], set()
    for sq in sqs:
        q = " ".join(sq.question.split())
        if q.lower() in seen or len(q) < 5:
            continue
        seen.add(q.lower())
        out.append({"id": f"q{len(out) + 1}", "question": q[:300], "rationale": sq.rationale[:300]})
        if len(out) >= cap:
            break
    return out


# ---------------------------------------------------------------- human review (HITL)
def human_review(state: ResearchState) -> dict:
    edited = interrupt({"plan": state["plan"]})
    sqs = [SubQuestion.model_validate(x) for x in (edited or state["plan"])]
    plan = _normalise_plan(sqs, get_settings().max_subquestions) or state["plan"]
    _emit("plan_approved", "human_review", subquestions=plan)
    return {"plan": plan}


def fan_out(state: ResearchState) -> list[Send]:
    return [
        Send(
            "researcher",
            WorkerInput(
                question=state["question"],
                sq=sq,
                query=sq["question"],
                round=0,
                exclude_urls=[],
                tokens_used=total_tokens(state.get("usage")),
                tool_calls_used=state.get("tool_calls", 0),
            ),
        )
        for sq in state["plan"]
    ]


# ---------------------------------------------------------------- researcher (parallel)
async def researcher(inp: WorkerInput) -> dict:
    s = get_settings()
    sq, rnd = inp["sq"], inp.get("round", 0)
    query = inp.get("query") or sq["question"]
    node = f"researcher:{sq['id']}"
    t0 = time.perf_counter()
    _emit("node_start", node, subquestion=sq, query=query, round=rnd)
    # hard budget: no new search/fetch/LLM work once the run's token or tool budget is spent
    if inp.get("tokens_used", 0) >= s.max_tokens_per_run or inp.get("tool_calls_used", 0) >= s.max_tool_calls:
        _emit("node_end", node, evidence=0, sources=0, seconds=0, skipped="budget")
        return {"notes": [f"{sq['id']}: skipped, run budget exhausted"]}
    tools = get_tools()
    try:
        hits, cached = await tools.search(query)
        _emit("tool_call", node, tool="search", query=query, results=len(hits), cached=cached)
        exclude = {normalize_url(u) for u in inp.get("exclude_urls", [])}
        candidates, seen = [], set()
        for h in hits:
            nu = normalize_url(h.url)
            if nu in exclude or nu in seen:
                continue
            seen.add(nu)
            candidates.append(h)
        # credibility-aware selection: keep search order but promote credible sources
        ranked = sorted(enumerate(candidates), key=lambda ih: (-score_source(ih[1].url, ih[1].title)[0], ih[0]))
        chosen = [h for _, h in ranked[: s.pages_per_subquestion]]
        pages = await asyncio.gather(*(tools.fetch(h.url) for h in chosen))
        tool_calls = 1 + len(chosen)

        sources: dict[str, dict] = {}
        page_texts: dict[str, str] = {}
        blocks: list[str] = []
        injections = 0
        for h, (page, pcached) in zip(chosen, pages, strict=True):
            sid = source_id_for(h.url)
            score, label, reasons = score_source(h.url, page.title or h.title)
            src = Source(
                id=sid,
                url=h.url,
                title=(page.title or h.title)[:200],
                domain=domain_of(h.url),
                snippet=h.snippet[:300],
                credibility=score,
                credibility_label=label,
                credibility_reasons=reasons,
                fetched=page.ok,
            )
            sources[sid] = src.model_dump()
            _emit("tool_call", node, tool="fetch", url=h.url, ok=page.ok, cached=pcached, error=page.error)
            _emit("source", node, source=src.model_dump(), subquestion_id=sq["id"])
            if page.ok:
                clean, hits_n = sanitize(page.text, s.page_chars)
                injections += hits_n
                page_texts[sid] = clean
                blocks.append(wrap(sid, src.title, clean))
        if injections:
            _emit("guard", node, neutralised_spans=injections)

        if not blocks:
            _emit("node_end", node, evidence=0, sources=len(sources), seconds=round(time.perf_counter() - t0, 2))
            return {
                "sources": sources,
                "tool_calls": tool_calls,
                "notes": [f"{sq['id']}: no readable pages for query '{query}'"],
            }

        extraction, usage = await get_llm().complete_json(
            prompts.EXTRACTOR,
            f"Overall question: {inp['question']}\nSub-question ({sq['id']}): {sq['question']}\n\n"
            + "\n\n".join(blocks),
            Extraction,
            fast=True,
        )
        evidence: dict[str, dict] = {}
        for i, ex in enumerate(extraction.evidence[:8]):
            if ex.source_id not in page_texts:
                continue
            found = quote_in_text(ex.quote, page_texts[ex.source_id])
            ev = Evidence(
                id=f"{sq['id']}.r{rnd}.{i + 1}",
                subquestion_id=sq["id"],
                claim=ex.claim[:500],
                quote=ex.quote[:800],
                source_id=ex.source_id,
                quote_found=found,
                verdict="pending" if found else "unsupported",
                verdict_reason="" if found else "quote not found verbatim in the fetched page",
            )
            evidence[ev.id] = ev.model_dump()
            _emit("evidence", node, evidence=ev.model_dump())
        u = usage.model_dump()
        _usage_event(node, u)
        _emit(
            "node_end", node, evidence=len(evidence), sources=len(sources), seconds=round(time.perf_counter() - t0, 2)
        )
        return {"sources": sources, "evidence": evidence, "usage": u, "tool_calls": tool_calls}
    except Exception as e:  # a failing worker must not sink the run
        log.exception("researcher_failed", sq=sq["id"])
        _emit("error", node, message=f"{type(e).__name__}: {str(e)[:200]}")
        return {"notes": [f"{sq['id']}: researcher failed ({type(e).__name__})"], "tool_calls": 1}


# ---------------------------------------------------------------- critic / verifier
def _dedupe(evidence: dict[str, dict]) -> dict[str, dict]:
    """Mark duplicate (same source + same normalised quote) evidence so it is verified once."""
    seen: dict[tuple[str, str], str] = {}
    updates: dict[str, dict] = {}
    for eid, ev in sorted(evidence.items()):
        key = (ev["source_id"], " ".join(ev["quote"].lower().split())[:200])
        if key in seen and ev.get("verdict") == "pending":
            updates[eid] = {"verdict": "unsupported", "verdict_reason": f"duplicate of {seen[key]}", "duplicate": True}
        else:
            seen.setdefault(key, eid)
    return updates


async def critic(state: ResearchState) -> dict:
    s = get_settings()
    _emit("node_start", "critic", loop=state.get("loop", 0))
    evidence = state.get("evidence", {})
    updates = _dedupe(evidence)
    pending = [ev for eid, ev in evidence.items() if ev.get("verdict") == "pending" and eid not in updates]
    usage_total: dict = {}

    async def verify(batch: list[dict]) -> tuple[Verification, dict]:
        items = "\n\n".join(
            f'<item evidence_id="{ev["id"]}">\nCLAIM: {ev["claim"]}\n'
            f"<untrusted_source>QUOTE: {ev['quote']}</untrusted_source>\n</item>"
            for ev in batch
        )
        v, u = await get_llm().complete_json(prompts.VERIFIER, items, Verification, fast=True)
        return v, u.model_dump()

    batches = [pending[i : i + 15] for i in range(0, len(pending), 15)]
    results = await asyncio.gather(*(verify(b) for b in batches), return_exceptions=True)
    from .state import add_usage

    for batch, res in zip(batches, results, strict=True):
        if isinstance(res, BaseException):
            for ev in batch:  # fail closed: unverifiable claims don't reach the report
                updates[ev["id"]] = {"verdict": "unsupported", "verdict_reason": "verifier error"}
                _emit("verdict", "critic", evidence_id=ev["id"], **updates[ev["id"]])
            continue
        ver, u = res
        usage_total = add_usage(usage_total, u)
        by_id = {c.evidence_id: c for c in ver.checks}
        for ev in batch:
            c = by_id.get(ev["id"])
            upd = (
                {"verdict": c.verdict, "verdict_reason": c.reason[:300]}
                if c
                else {"verdict": "unsupported", "verdict_reason": "not assessed by verifier"}
            )
            updates[ev["id"]] = upd
            _emit("verdict", "critic", evidence_id=ev["id"], **upd)

    merged = {eid: {**ev, **updates.get(eid, {})} for eid, ev in evidence.items()}
    loop = state.get("loop", 0) + 1
    # coverage: sub-questions with < 2 supported claims get one targeted re-search
    thin = []
    for sq in state["plan"]:
        n = sum(1 for ev in merged.values() if ev["subquestion_id"] == sq["id"] and ev["verdict"] == "supported")
        if n < 2:
            thin.append(sq)
    used_tokens = total_tokens(add_usage(state.get("usage"), usage_total))
    used_calls = state.get("tool_calls", 0)
    requeries: list[dict] = []
    notes: list[str] = []
    budget_ok = (
        used_tokens < 0.6 * s.max_tokens_per_run
        and used_calls + len(thin) * (1 + s.pages_per_subquestion) <= s.max_tool_calls
    )
    if thin and loop <= s.max_verify_loops and budget_ok:
        rq, u = await get_llm().complete_json(
            prompts.REQUERY,
            "\n".join(f"{sq['id']}: {sq['question']}" for sq in thin),
            Requeries,
            fast=True,
        )
        usage_total = add_usage(usage_total, u.model_dump())
        valid = {sq["id"]: sq for sq in thin}
        requeries = [
            {"sq": valid[r.subquestion_id], "query": r.new_query[:300]}
            for r in rq.requeries
            if r.subquestion_id in valid
        ]
    elif thin and not budget_ok:
        notes.append("re-research skipped: token/tool budget reached")
    elif thin:
        notes.append(f"re-research loop limit ({s.max_verify_loops}) reached")

    counts = {
        k: sum(1 for ev in merged.values() if ev["verdict"] == k) for k in ("supported", "partial", "unsupported")
    }
    if usage_total:
        _usage_event("critic", usage_total)
    _emit("node_end", "critic", loop=loop, **counts, requeries=[r["query"] for r in requeries], notes=notes)
    return {"evidence": updates, "usage": usage_total, "loop": loop, "requeries": requeries, "notes": notes}


def route_after_critic(state: ResearchState) -> list[Send] | str:
    rqs = state.get("requeries") or []
    if not rqs:
        return "writer"
    fetched = [src["url"] for src in state.get("sources", {}).values()]
    return [
        Send(
            "researcher",
            WorkerInput(
                question=state["question"],
                sq=r["sq"],
                query=r["query"],
                round=state.get("loop", 1),
                exclude_urls=fetched,
                tokens_used=total_tokens(state.get("usage")),
                tool_calls_used=state.get("tool_calls", 0),
            ),
        )
        for r in rqs
    ]


# ---------------------------------------------------------------- writer
async def writer(state: ResearchState) -> dict:
    _emit("node_start", "writer")
    sources = state.get("sources", {})
    plan_order = {sq["id"]: i for i, sq in enumerate(state["plan"])}
    usable = sorted(
        (ev for ev in state.get("evidence", {}).values() if ev["verdict"] in ("supported", "partial")),
        key=lambda ev: (plan_order.get(ev["subquestion_id"], 99), ev["id"]),
    )
    unverified = sum(
        1 for ev in state.get("evidence", {}).values() if ev["verdict"] == "unsupported" and not ev.get("duplicate")
    )
    numbering: dict[str, int] = {}
    for ev in usable:
        numbering.setdefault(ev["source_id"], len(numbering) + 1)
    report_sources = [
        ReportSource(
            n=n,
            source_id=sid,
            url=sources[sid]["url"],
            title=sources[sid].get("title") or sources[sid]["url"],
            domain=sources[sid].get("domain", ""),
            credibility_label=sources[sid].get("credibility_label", "medium"),
            quotes=[ev["quote"] for ev in usable if ev["source_id"] == sid][:6],
        )
        for sid, n in numbering.items()
    ]

    if not usable:
        md = (
            f"# Insufficient verified evidence\n\nThe agent could not find claims that passed verification "
            f"for: *{state['question']}*. Try rephrasing the question or editing the plan."
        )
        await _stream_static(md)
        rep = Report(markdown=md, sources=[], unverified_claims=unverified)
        _emit("node_end", "writer", cited_sentence_ratio=0, sources=0)
        return {"report": rep.model_dump()}

    lines = []
    for sq in state["plan"]:
        evs = [ev for ev in usable if ev["subquestion_id"] == sq["id"]]
        lines.append(f"\n### Sub-question {sq['id']}: {sq['question']}")
        if not evs:
            lines.append("(no verified evidence)")
        for ev in evs:
            src = sources[ev["source_id"]]
            tag = "" if ev["verdict"] == "supported" else " (partially supported)"
            lines.append(
                f"[{numbering[ev['source_id']]}] ({src.get('domain')}, credibility "
                f'{src.get("credibility_label")}){tag} {ev["claim"]}\n    quote: "{ev["quote"]}"'
            )
    user = f"Question: {state['question']}\n\nNumbered evidence:\n" + "\n".join(lines)

    async def on_token(tok: str) -> None:
        _emit("token", "writer", text=tok)

    md, usage = await get_llm().stream_text(prompts.WRITER, user, on_token)
    clean, dropped, ratio = check_citations(md, set(numbering.values()))
    rep = Report(
        markdown=clean,
        sources=report_sources,
        cited_sentence_ratio=ratio,
        dropped_citations=dropped,
        unverified_claims=unverified,
    )
    u = usage.model_dump()
    _usage_event("writer", u)
    _emit("node_end", "writer", cited_sentence_ratio=ratio, dropped_citations=dropped, sources=len(report_sources))
    return {"report": rep.model_dump(), "usage": u}


async def _stream_static(text: str) -> None:
    for i in range(0, len(text), 40):
        _emit("token", "writer", text=text[i : i + 40])
