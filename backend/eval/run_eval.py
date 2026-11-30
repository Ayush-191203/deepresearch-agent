"""Reproducible evaluation:  `make eval`  (or `uv run python -m eval.run_eval`).

Per question the full agent runs (plan auto-approved, no human edits), then:
  * coverage      LLM judge: fraction of hand-labelled key points the report states
  * faithfulness  LLM judge: each cited sentence vs. the verified quotes of the sources it cites
  * citations     deterministic: invalid [n] markers removed, share of sentences cited,
                  share of extracted quotes that were NOT found verbatim in the page
  * cost / latency / tokens from the run itself
Results: eval/results/latest.json + eval/results/RESULTS.md (README table is copied from it).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import statistics
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from app.config import get_settings
from app.llm import OpenAICompatLLM
from scripts.run_once import run_question

HERE = Path(__file__).parent
OUT = HERE / "results"


class PointCheck(BaseModel):
    index: int
    covered: bool
    reason: str = ""


class Coverage(BaseModel):
    points: list[PointCheck]


class SentenceCheck(BaseModel):
    index: int
    verdict: Literal["supported", "partial", "unsupported"]
    reason: str = ""


class Faithfulness(BaseModel):
    sentences: list[SentenceCheck]


COVERAGE_SYS = """You grade a research report against a list of required key points.
For each key point decide if the report clearly states it (paraphrase is fine; numbers/dates must match).
Be strict: vague or partial mentions are NOT covered."""

FAITH_SYS = """You check whether report sentences are supported by the source quotes they cite.
For each sentence: "supported" if the cited quotes state everything in the sentence, "partial" if only
some of it, "unsupported" if not at all or contradicted. Judge only against the given quotes, not your
own knowledge."""

_CITE = re.compile(r"\[(\d{1,3})\]")


def cited_sentences(md: str) -> list[tuple[str, list[int]]]:
    out = []
    for line in md.splitlines():
        line = line.strip().lstrip("-*0123456789. ").strip()
        if not line or line.startswith("#"):
            continue
        for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"(])", line):
            nums = [int(n) for n in _CITE.findall(s)]
            if nums and len(s) > 20:
                out.append((_CITE.sub("", s).strip(), sorted(set(nums))))
    return out


def judge_llm() -> OpenAICompatLLM:
    s = get_settings().model_copy()
    # A different (stronger) model judges than the one that wrote the report; no silent fallback,
    # so every score in a run comes from the same judge.
    # Default judge: gemini-3.1-flash-lite (fits the free tier's daily quota). For a stronger judge,
    # e.g. EVAL_JUDGE_MODEL=gemini-3-flash-preview EVAL_JUDGE_PRICE_IN=0.5 EVAL_JUDGE_PRICE_OUT=3 make eval-rescore
    s.llm_model = os.getenv("EVAL_JUDGE_MODEL", "gemini-3.1-flash-lite")
    s.llm_fallback_model = ""
    s.llm_price_in = float(os.getenv("EVAL_JUDGE_PRICE_IN", "0.25"))
    s.llm_price_out = float(os.getenv("EVAL_JUDGE_PRICE_OUT", "1.50"))
    return OpenAICompatLLM(s)


async def score(item: dict, res: dict, judge: OpenAICompatLLM) -> dict:
    rep = res["report"] or {"markdown": "", "sources": []}
    md = rep["markdown"]
    pts = "\n".join(f"{i}. {p}" for i, p in enumerate(item["key_points"]))
    cov, cu = await judge.complete_json(COVERAGE_SYS, f"KEY POINTS:\n{pts}\n\nREPORT:\n{md}", Coverage)
    covered = {p.index for p in cov.points if p.covered}
    coverage = len(covered & set(range(len(item["key_points"])))) / len(item["key_points"])

    quotes = {s["n"]: s["quotes"] for s in rep["sources"]}
    sents = cited_sentences(md)
    verdicts: list[str] = []
    fu_cost = 0.0
    for i in range(0, len(sents), 20):
        chunk = sents[i : i + 20]
        body = "\n\n".join(
            f'<sentence index="{j}">{s}\nCITED QUOTES:\n'
            + "\n".join(f"- [{n}] {q}" for n in nums for q in quotes.get(n, ["(missing source)"]))
            + "\n</sentence>"
            for j, (s, nums) in enumerate(chunk)
        )
        f, fu = await judge.complete_json(FAITH_SYS, body, Faithfulness)
        fu_cost += fu.cost_usd
        by = {c.index: c.verdict for c in f.sentences}
        verdicts += [by.get(j, "unsupported") for j in range(len(chunk))]

    ev = res["evidence"]
    loops = sum(1 for e in res["events"] if e["type"] == "node_start" and e.get("node") == "critic")
    return {
        "id": item["id"],
        "ok": bool(rep["markdown"]) and bool(rep["sources"]),
        "coverage": round(coverage, 3),
        "missed_points": [p for i, p in enumerate(item["key_points"]) if i not in covered],
        "cited_sentences": len(verdicts),
        "faith_supported": verdicts.count("supported"),
        "faith_partial": verdicts.count("partial"),
        "faith_unsupported": verdicts.count("unsupported"),
        "cited_sentence_ratio": rep.get("cited_sentence_ratio", 0),
        "dropped_citations": rep.get("dropped_citations", 0),
        "extracted_claims": len(ev),
        "quotes_not_verbatim": sum(1 for e in ev if not e["quote_found"]),
        "verifier_rejected": sum(
            1 for e in ev if e["quote_found"] and e["verdict"] == "unsupported" and not e.get("duplicate")
        ),
        "critic_loops": loops,
        "sources_read": sum(1 for s in res["sources"].values() if s.get("fetched")),
        "sources_cited": len(rep["sources"]),
        "cost_usd": res["usage"].get("cost_usd", 0),
        "tokens": res["usage"].get("prompt_tokens", 0) + res["usage"].get("completion_tokens", 0),
        "llm_calls": res["usage"].get("llm_calls", 0),
        "tool_calls": res["tool_calls"],
        "latency_s": res["latency_s"],
        "judge_cost_usd": round(cu.cost_usd + fu_cost, 6),
    }


def pct(xs: list[float], q: float) -> float:
    xs = sorted(xs)
    k = (len(xs) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def aggregate(rows: list[dict], n_total: int) -> dict:
    ok = [r for r in rows if r["ok"]]
    sent = sum(r["cited_sentences"] for r in ok) or 1
    claims = sum(r["extracted_claims"] for r in ok) or 1
    return {
        "questions": n_total,
        "completed": len(ok),
        "coverage_mean": round(statistics.mean(r["coverage"] for r in ok), 3) if ok else 0,
        "faithfulness_supported": round(sum(r["faith_supported"] for r in ok) / sent, 3),
        "faithfulness_supported_or_partial": round(
            sum(r["faith_supported"] + r["faith_partial"] for r in ok) / sent, 3
        ),
        "cited_sentence_ratio_mean": round(statistics.mean(r["cited_sentence_ratio"] for r in ok), 3) if ok else 0,
        "invalid_citations_removed": sum(r["dropped_citations"] for r in ok),
        "quotes_not_verbatim_rate": round(sum(r["quotes_not_verbatim"] for r in ok) / claims, 3),
        "verifier_rejected_rate": round(sum(r["verifier_rejected"] for r in ok) / claims, 3),
        "runs_with_re_research": sum(1 for r in ok if r["critic_loops"] > 1),
        "cost_usd_mean": round(statistics.mean(r["cost_usd"] for r in ok), 4) if ok else 0,
        "cost_usd_total": round(sum(r["cost_usd"] for r in rows), 4),
        "latency_s_p50": round(pct([r["latency_s"] for r in ok], 0.5), 1) if ok else 0,
        "latency_s_p95": round(pct([r["latency_s"] for r in ok], 0.95), 1) if ok else 0,
        "tokens_mean": round(statistics.mean(r["tokens"] for r in ok)) if ok else 0,
        "sources_read_mean": round(statistics.mean(r["sources_read"] for r in ok), 1) if ok else 0,
    }


def markdown(agg: dict, meta: dict, rows: list[dict]) -> str:
    a = agg
    lines = [
        f"# Eval results — {meta['date']}",
        "",
        f"Model `{meta['model']}` · judge `{meta['judge']}` · search `{meta['search']}` · "
        f"{a['completed']}/{a['questions']} questions completed",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Key-point coverage (LLM judge) | **{a['coverage_mean']:.0%}** |",
        f"| Faithfulness: cited sentences fully supported by their quotes | **{a['faithfulness_supported']:.0%}** |",
        f"| Faithfulness: supported or partially supported | {a['faithfulness_supported_or_partial']:.0%} |",
        f"| Sentences carrying a citation | {a['cited_sentence_ratio_mean']:.0%} |",
        f"| Invalid citation markers removed by post-check | {a['invalid_citations_removed']} |",
        f"| Extracted quotes rejected (not verbatim in page) | {a['quotes_not_verbatim_rate']:.0%} |",
        f"| Claims rejected by the verifier | {a['verifier_rejected_rate']:.0%} |",
        f"| Runs that triggered re-research | {a['runs_with_re_research']} |",
        f"| Cost per run (mean) | ${a['cost_usd_mean']:.4f} |",
        f"| Latency p50 / p95 | {a['latency_s_p50']}s / {a['latency_s_p95']}s |",
        f"| Tokens per run (mean) | {a['tokens_mean']:,} |",
        f"| Sources read per run (mean) | {a['sources_read_mean']} |",
        "",
        "## Per question",
        "",
        "| id | coverage | faithful | cited | cost | latency | missed key points |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        if not r.get("ok"):
            lines.append(f"| {r['id']} | failed | | | | | {r.get('error', '')[:80]} |")
            continue
        f = r["faith_supported"] / r["cited_sentences"] if r["cited_sentences"] else 0
        lines.append(
            f"| {r['id']} | {r['coverage']:.0%} | {f:.0%} | {r['cited_sentence_ratio']:.0%} | "
            f"${r['cost_usd']:.4f} | {r['latency_s']}s | {'; '.join(r['missed_points'])[:120]} |"
        )
    return "\n".join(lines) + "\n"


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only", default="")
    ap.add_argument("--concurrency", type=int, default=2)
    ap.add_argument("--rescore", action="store_true", help="re-judge saved raw runs without re-running the agent")
    ap.add_argument("--retry-failed", action="store_true", help="redo only failed rows of latest.json")
    a = ap.parse_args()
    s = get_settings()
    items = json.loads((HERE / "dataset.json").read_text(encoding="utf-8"))["items"]
    if a.only:
        items = [i for i in items if i["id"] in a.only.split(",")]
    if a.limit:
        items = items[: a.limit]
    kept: dict[str, dict] = {}
    if a.retry_failed and (OUT / "latest.json").exists():
        prev = json.loads((OUT / "latest.json").read_text(encoding="utf-8"))["rows"]
        kept = {r["id"]: r for r in prev if r.get("ok")}
        items = [i for i in items if i["id"] not in kept]
    judge = judge_llm()
    sem = asyncio.Semaphore(a.concurrency)
    (OUT / "raw").mkdir(parents=True, exist_ok=True)

    async def one(item: dict) -> dict:
        async with sem:
            t0 = time.time()
            try:
                raw = OUT / "raw" / f"{item['id']}.json"
                if a.rescore and raw.exists():
                    res = json.loads(raw.read_text(encoding="utf-8"))
                else:
                    res = await run_question(item["question"], verbose=False)
                    raw.write_text(json.dumps(res, indent=1), encoding="utf-8")
                row = await score(item, res, judge)
            except Exception as e:  # recorded, never silently dropped
                row = {"id": item["id"], "ok": False, "error": f"{type(e).__name__}: {e}", "cost_usd": 0}
            print(
                f"[{time.time() - t0:5.0f}s] {item['id']:<20} "
                + (
                    f"cov={row['coverage']:.2f} faith={row['faith_supported']}/{row['cited_sentences']} "
                    f"${row['cost_usd']:.4f}"
                    if row.get("ok")
                    else f"FAILED {row.get('error', '')[:100]}"
                ),
                flush=True,
            )
            return row

    fresh = {r["id"]: r for r in await asyncio.gather(*(one(i) for i in items))}
    order = [i["id"] for i in json.loads((HERE / "dataset.json").read_text(encoding="utf-8"))["items"]]
    rows = [kept.get(i) or fresh[i] for i in order if i in kept or i in fresh]
    items = rows
    agg = aggregate(rows, len(items))
    meta = {
        "date": datetime.now(UTC).strftime("%Y-%m-%d"),
        "model": s.llm_model,
        "judge": judge.s.llm_model,
        "search": "tavily" if s.tavily_api_key else "duckduckgo",
    }
    (OUT / "latest.json").write_text(
        json.dumps({"meta": meta, "aggregate": agg, "rows": rows}, indent=1), encoding="utf-8"
    )
    (OUT / "RESULTS.md").write_text(markdown(agg, meta, rows), encoding="utf-8")
    print(json.dumps(agg, indent=1))


if __name__ == "__main__":
    asyncio.run(main())
