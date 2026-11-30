"""Pydantic schemas: structured LLM outputs, API payloads and run records."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


# ---------- LLM structured outputs ----------
class SubQuestion(BaseModel):
    id: str = Field(description="short id like q1")
    question: str = Field(min_length=5, max_length=300)
    rationale: str = Field(default="", max_length=300)


class Plan(BaseModel):
    subquestions: list[SubQuestion] = Field(min_length=1, max_length=8)


class ExtractedEvidence(BaseModel):
    claim: str = Field(description="one atomic factual claim answering the sub-question")
    quote: str = Field(description="verbatim sentence(s) from the source supporting the claim")
    source_id: str


class Extraction(BaseModel):
    evidence: list[ExtractedEvidence] = Field(default_factory=list, max_length=12)


class ClaimCheck(BaseModel):
    evidence_id: str
    verdict: Literal["supported", "partial", "unsupported"]
    reason: str = ""


class Verification(BaseModel):
    checks: list[ClaimCheck] = Field(default_factory=list)


class Requery(BaseModel):
    subquestion_id: str
    new_query: str


class Requeries(BaseModel):
    requeries: list[Requery] = Field(default_factory=list)


# ---------- Domain records (stored in graph state as dicts) ----------
class Source(BaseModel):
    id: str
    url: str
    title: str = ""
    domain: str = ""
    snippet: str = ""
    credibility: float = 0.5
    credibility_label: Literal["high", "medium", "low"] = "medium"
    credibility_reasons: list[str] = Field(default_factory=list)
    fetched: bool = False


class Evidence(BaseModel):
    id: str
    subquestion_id: str
    claim: str
    quote: str
    source_id: str
    quote_found: bool = True
    verdict: Literal["supported", "partial", "unsupported", "pending"] = "pending"
    verdict_reason: str = ""


class Usage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    llm_calls: int = 0
    cost_usd: float = 0.0

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens

    def __add__(self, other: Usage) -> Usage:
        return Usage(
            prompt_tokens=self.prompt_tokens + other.prompt_tokens,
            completion_tokens=self.completion_tokens + other.completion_tokens,
            llm_calls=self.llm_calls + other.llm_calls,
            cost_usd=round(self.cost_usd + other.cost_usd, 6),
        )


class ReportSource(BaseModel):
    n: int
    source_id: str
    url: str
    title: str
    domain: str
    credibility_label: str
    quotes: list[str] = Field(default_factory=list)


class Report(BaseModel):
    markdown: str
    sources: list[ReportSource]
    cited_sentence_ratio: float = 0.0
    dropped_citations: int = 0
    unverified_claims: int = 0


# ---------- API ----------
class RunStatus(StrEnum):
    planning = "planning"
    awaiting_approval = "awaiting_approval"
    researching = "researching"
    writing = "writing"
    done = "done"
    failed = "failed"


class CreateRun(BaseModel):
    question: str = Field(min_length=10, max_length=500)

    @field_validator("question")
    @classmethod
    def strip(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 10:
            raise ValueError("question too short")
        return v


class PlanEdit(BaseModel):
    subquestions: list[SubQuestion] = Field(min_length=1, max_length=8)


class RunEvent(BaseModel):
    seq: int
    type: str
    ts: str = Field(default_factory=now_iso)
    node: str | None = None
    data: dict[str, Any] = Field(default_factory=dict)


class RunSummary(BaseModel):
    id: str
    question: str
    status: RunStatus
    created_at: str
    updated_at: str
    cost_usd: float = 0.0
    total_tokens: int = 0
    latency_s: float | None = None
    is_demo: bool = False


class RunDetail(RunSummary):
    plan: list[SubQuestion] = Field(default_factory=list)
    sources: dict[str, Source] = Field(default_factory=dict)
    evidence: list[Evidence] = Field(default_factory=list)
    report: Report | None = None
    usage: Usage = Field(default_factory=Usage)
    error: str | None = None
    events: list[RunEvent] = Field(default_factory=list)
