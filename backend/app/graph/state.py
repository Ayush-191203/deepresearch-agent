"""Graph state. Plain dicts (validated by Pydantic at node boundaries) keep checkpoints portable."""

from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


def merge_by_id(old: dict[str, dict] | None, new: dict[str, dict] | None) -> dict[str, dict]:
    """Field-level merge so parallel workers add items and the critic can update verdicts."""
    out = dict(old or {})
    for k, v in (new or {}).items():
        out[k] = {**out.get(k, {}), **v}
    return out


def add_usage(old: dict | None, new: dict | None) -> dict:
    old, new = old or {}, new or {}
    keys = ("prompt_tokens", "completion_tokens", "llm_calls", "cost_usd")
    out = {k: (old.get(k, 0) or 0) + (new.get(k, 0) or 0) for k in keys}
    out["cost_usd"] = round(out["cost_usd"], 6)
    return out


class ResearchState(TypedDict, total=False):
    question: str
    plan: list[dict]
    sources: Annotated[dict[str, dict], merge_by_id]
    evidence: Annotated[dict[str, dict], merge_by_id]
    usage: Annotated[dict, add_usage]
    tool_calls: Annotated[int, operator.add]
    notes: Annotated[list[str], operator.add]
    loop: int
    requeries: list[dict]
    report: dict | None


class WorkerInput(TypedDict, total=False):
    question: str
    sq: dict
    query: str
    round: int
    exclude_urls: list[str]
    tokens_used: int
    tool_calls_used: int


def total_tokens(usage: dict[str, Any] | None) -> int:
    u = usage or {}
    return int(u.get("prompt_tokens", 0)) + int(u.get("completion_tokens", 0))
