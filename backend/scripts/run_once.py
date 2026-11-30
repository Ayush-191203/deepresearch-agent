"""Run one research question end-to-end (plan auto-approved). Used for smoke tests, eval and demo recording.

uv run python -m scripts.run_once "your question" [--out run.json]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.graph.build import build_graph
from app.models import now_iso


async def run_question(question: str, verbose: bool = True) -> dict[str, Any]:
    graph = build_graph(InMemorySaver())
    cfg = {"configurable": {"thread_id": f"cli-{time.time_ns()}"}, "recursion_limit": 40}
    events: list[dict] = []
    t0 = time.perf_counter()

    async def drive(inp: Any) -> None:
        async for mode, chunk in graph.astream(inp, cfg, stream_mode=["custom", "updates"]):
            if mode == "custom":
                events.append({"seq": len(events), "ts": now_iso(), **chunk})
                if verbose and chunk["type"] not in ("token", "usage"):
                    d = chunk.get("data", {})
                    brief = {
                        k: v
                        for k, v in d.items()
                        if k
                        in (
                            "query",
                            "url",
                            "ok",
                            "results",
                            "evidence",
                            "supported",
                            "partial",
                            "unsupported",
                            "requeries",
                            "verdict",
                            "seconds",
                            "cited_sentence_ratio",
                        )
                    }
                    if chunk["type"] == "evidence":
                        brief = {"claim": d["evidence"]["claim"][:90], "quote_found": d["evidence"]["quote_found"]}
                    print(
                        f"{time.perf_counter() - t0:6.1f}s {chunk['type']:<12} {chunk.get('node') or '':<16} "
                        f"{json.dumps(brief)[:160]}"
                    )

    await drive({"question": question})
    plan = (await graph.aget_state(cfg)).values["plan"]
    if verbose:
        print("PLAN:", *[f"  {p['id']}: {p['question']}" for p in plan], sep="\n")
    await drive(Command(resume=plan))
    state = (await graph.aget_state(cfg)).values
    return {
        "question": question,
        "plan": plan,
        "sources": state.get("sources", {}),
        "evidence": list(state.get("evidence", {}).values()),
        "report": state.get("report"),
        "usage": state.get("usage", {}),
        "tool_calls": state.get("tool_calls", 0),
        "notes": state.get("notes", []),
        "latency_s": round(time.perf_counter() - t0, 2),
        "events": events,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("--out")
    a = ap.parse_args()
    res = asyncio.run(run_question(a.question))
    print("\n" + (res["report"] or {}).get("markdown", "<no report>"))
    print("\nUSAGE", res["usage"], "tool_calls", res["tool_calls"], "latency", res["latency_s"], "notes", res["notes"])
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(res, f, indent=1)


if __name__ == "__main__":
    main()
