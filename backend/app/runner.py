"""Drives graph runs in background tasks and fans events out to SSE subscribers."""

from __future__ import annotations

import asyncio
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

import structlog
from langgraph.types import Command

from .models import (
    Evidence,
    Report,
    RunDetail,
    RunEvent,
    RunStatus,
    Source,
    SubQuestion,
    Usage,
    now_iso,
)
from .store import RunStore

log = structlog.get_logger()
RUN_TIMEOUT_S = 420
EVICT_AFTER_S = 300  # keep finished runs in memory briefly for late SSE subscribers
TERMINAL = {RunStatus.done, RunStatus.failed}


@dataclass
class RunHandle:
    detail: RunDetail
    cond: asyncio.Condition = field(default_factory=asyncio.Condition)
    task: asyncio.Task | None = None
    approve_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    active_seconds: float = 0.0


class RunManager:
    def __init__(self, graph: Any, store: RunStore):
        self.graph = graph
        self.store = store
        self.handles: dict[str, RunHandle] = {}

    # ------------------------------------------------------------------ public API
    async def create(self, question: str) -> RunDetail:
        rid = uuid.uuid4().hex[:12]
        ts = now_iso()
        detail = RunDetail(id=rid, question=question, status=RunStatus.planning, created_at=ts, updated_at=ts)
        h = RunHandle(detail=detail)
        self.handles[rid] = h
        await self._event(h, "run_status", None, status=detail.status.value, question=question)
        await self.store.save(detail)
        h.task = asyncio.create_task(self._drive(h, {"question": question}))
        return detail

    async def approve(self, run_id: str, plan: list[SubQuestion]) -> RunDetail:
        h = await self._handle(run_id)
        if h is None:
            raise KeyError(run_id)
        async with h.approve_lock:
            if h.detail.status != RunStatus.awaiting_approval:
                raise ValueError(f"run is {h.detail.status.value}, not awaiting approval")
            if h.task and not h.task.done():  # let the paused run flush its checkpoint before resuming
                await h.task
            h.detail.status = RunStatus.researching
            await self._event(h, "run_status", None, status=h.detail.status.value)
            h.task = asyncio.create_task(self._drive(h, Command(resume=[sq.model_dump() for sq in plan])))
        return h.detail

    async def get(self, run_id: str) -> RunDetail | None:
        h = self.handles.get(run_id)
        return h.detail if h else await self.store.get(run_id)

    async def subscribe(self, run_id: str, after: int = -1):
        """Async generator of events with seq > after; ends when the run reaches a terminal state."""
        h = self.handles.get(run_id)
        if h is None:
            detail = await self.store.get(run_id)
            if detail is None:
                return
            for e in detail.events:
                if e.seq > after:
                    yield e
            return
        idx = after + 1
        while True:
            async with h.cond:
                await h.cond.wait_for(lambda i=idx: i < len(h.detail.events) or h.detail.status in TERMINAL)
                batch = h.detail.events[idx:]
            for e in batch:
                yield e
            idx += len(batch)
            if h.detail.status in TERMINAL and idx >= len(h.detail.events):
                return

    # ------------------------------------------------------------------ internals
    async def _handle(self, run_id: str) -> RunHandle | None:
        if run_id in self.handles:
            return self.handles[run_id]
        detail = await self.store.get(run_id)  # e.g. awaiting approval across a restart
        if detail is None:
            return None
        # another request may have loaded it while we awaited the store: keep the first handle
        return self.handles.setdefault(run_id, RunHandle(detail=detail))

    async def _event(self, h: RunHandle, type_: str, node: str | None, **data: Any) -> None:
        async with h.cond:
            h.detail.events.append(RunEvent(seq=len(h.detail.events), type=type_, node=node, data=data))
            h.detail.updated_at = now_iso()
            h.cond.notify_all()

    def _apply(self, h: RunHandle, ev: dict) -> None:
        d, data = h.detail, ev.get("data", {})
        t = ev["type"]
        if t == "source":
            d.sources[data["source"]["id"]] = Source.model_validate(data["source"])
        elif t == "evidence":
            e = Evidence.model_validate(data["evidence"])
            d.evidence = [x for x in d.evidence if x.id != e.id] + [e]
        elif t == "verdict":
            for x in d.evidence:
                if x.id == data["evidence_id"]:
                    x.verdict, x.verdict_reason = data["verdict"], data.get("verdict_reason", "")
        elif t == "usage":
            d.usage = d.usage + Usage.model_validate(data)
            d.cost_usd, d.total_tokens = d.usage.cost_usd, d.usage.total_tokens
        elif t == "plan_approved":
            d.plan = [SubQuestion.model_validate(x) for x in data["subquestions"]]
        elif t == "node_start" and ev.get("node") == "writer":
            d.status = RunStatus.writing

    async def _drive(self, h: RunHandle, inp: Any) -> None:
        cfg = {"configurable": {"thread_id": h.detail.id}, "recursion_limit": 40}
        t0 = time.perf_counter()
        try:
            async with asyncio.timeout(RUN_TIMEOUT_S):
                async for mode, chunk in self.graph.astream(inp, cfg, stream_mode=["custom", "updates"]):
                    if mode == "custom":
                        prev = h.detail.status
                        self._apply(h, chunk)
                        if h.detail.status != prev:
                            await self._event(h, "run_status", None, status=h.detail.status.value)
                        await self._event(h, chunk["type"], chunk.get("node"), **chunk.get("data", {}))
                    elif mode == "updates":
                        await self._on_update(h, chunk)
            h.active_seconds += time.perf_counter() - t0
            if h.detail.status != RunStatus.awaiting_approval:
                h.detail.status = RunStatus.done
                h.detail.latency_s = round(h.active_seconds, 2)
                await self._event(
                    h,
                    "run_status",
                    None,
                    status="done",
                    latency_s=h.detail.latency_s,
                    usage=h.detail.usage.model_dump(),
                )
        except asyncio.CancelledError:
            h.detail.status = RunStatus.failed
            h.detail.error = "The server restarted during this run."
            raise
        except Exception as e:
            log.exception("run_failed", run=h.detail.id)
            h.detail.status = RunStatus.failed
            msg = "run timed out" if isinstance(e, TimeoutError) else f"{type(e).__name__}: {str(e)[:300]}"
            h.detail.error = msg
            await self._event(h, "run_status", None, status="failed", error=msg)
        finally:
            await self.store.save(h.detail)
            async with h.cond:
                h.cond.notify_all()
            if h.detail.status in TERMINAL:  # free memory; the store serves it from now on
                asyncio.get_running_loop().call_later(EVICT_AFTER_S, self._evict, h.detail.id)

    async def shutdown(self) -> None:
        """Cancel in-flight runs so each records its final state before the store closes."""
        tasks = [h.task for h in self.handles.values() if h.task and not h.task.done()]
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    def _evict(self, run_id: str) -> None:
        h = self.handles.get(run_id)
        if h and h.detail.status in TERMINAL:
            del self.handles[run_id]

    async def _on_update(self, h: RunHandle, chunk: dict) -> None:
        if "__interrupt__" in chunk:
            payload = chunk["__interrupt__"][0].value
            h.detail.plan = [SubQuestion.model_validate(x) for x in payload["plan"]]
            h.detail.status = RunStatus.awaiting_approval
            await self._event(h, "plan", "planner", subquestions=[s.model_dump() for s in h.detail.plan])
            await self._event(h, "run_status", None, status=h.detail.status.value)
            await self.store.save(h.detail)
            return
        for node, out in chunk.items():
            if not isinstance(out, dict):
                continue
            if node == "writer" and out.get("report"):
                h.detail.report = Report.model_validate(out["report"])
                await self._event(h, "report", "writer", report=h.detail.report.model_dump())
            if out.get("notes"):
                for n in out["notes"]:
                    await self._event(h, "note", node, message=n)
