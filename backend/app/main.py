"""FastAPI entrypoint: REST + SSE for research runs."""

from __future__ import annotations

import json
import logging
import os
import time
from collections import deque
from contextlib import asynccontextmanager
from datetime import date

import structlog
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from sse_starlette.sse import EventSourceResponse

from .config import get_settings
from .graph.build import build_graph
from .models import CreateRun, PlanEdit, RunDetail, RunSummary
from .runner import RunManager
from .store import RunStore

settings = get_settings()
logging.basicConfig(level=settings.log_level, format="%(message)s")
structlog.configure(
    processors=[structlog.processors.add_log_level, structlog.processors.TimeStamper(fmt="iso"),
                structlog.processors.JSONRenderer()],
)
log = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    store = RunStore()
    await store.open()
    if settings.database_url:  # optional Postgres checkpointer
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

        cm = AsyncPostgresSaver.from_conn_string(settings.database_url)
    else:
        from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

        cm = AsyncSqliteSaver.from_conn_string(str(settings.data_dir / "checkpoints.sqlite"))
    async with cm as saver:
        if settings.database_url:
            await saver.setup()
        app.state.runs = RunManager(build_graph(saver), store)
        log.info("startup", model=settings.llm_model, search="tavily" if settings.tavily_api_key else "ddg")
        yield
    await store.close()


app = FastAPI(title="DeepResearch Agent", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


# ------------------------------------------------------------------ rate limiting (in-process)
class RateLimiter:
    def __init__(self) -> None:
        self.by_ip: dict[str, deque[float]] = {}
        self.day: tuple[date, int] = (date.today(), 0)

    def check(self, ip: str) -> None:
        now = time.time()
        q = self.by_ip.setdefault(ip, deque())
        while q and now - q[0] > 3600:
            q.popleft()
        if len(q) >= settings.runs_per_ip_per_hour:
            raise HTTPException(429, f"Rate limit: {settings.runs_per_ip_per_hour} runs/hour per IP. "
                                     "Try the demo run meanwhile.")
        d, n = self.day
        if d != date.today():
            d, n = date.today(), 0
        if n >= settings.runs_per_day_global:
            raise HTTPException(429, "Daily run budget for this public demo is used up. Try the demo run.")
        q.append(now)
        self.day = (d, n + 1)


limiter = RateLimiter()


def client_ip(req: Request) -> str:
    fwd = req.headers.get("x-forwarded-for")
    return fwd.split(",")[0].strip() if fwd else (req.client.host if req.client else "unknown")


def runs(req: Request) -> RunManager:
    return req.app.state.runs


# ------------------------------------------------------------------ routes
@app.get("/", include_in_schema=False)
async def root() -> RedirectResponse:
    """People who open the API URL in a browser land on the app, not a JSON 404."""
    return RedirectResponse(settings.cors_origins.split(",")[0].strip() if settings.cors_origins != "*" else "/docs")


@app.get("/health")
async def health() -> dict:
    return {
        "status": "ok",
        "llm_configured": bool(settings.llm_api_key),
        "version": os.getenv("RENDER_GIT_COMMIT", "dev")[:7],
    }


@app.get("/api/config")
async def public_config() -> dict:
    return {
        "model": settings.llm_model,
        "search": "tavily" if settings.tavily_api_key else "duckduckgo",
        "budgets": {
            "max_subquestions": settings.max_subquestions,
            "max_tool_calls": settings.max_tool_calls,
            "max_tokens_per_run": settings.max_tokens_per_run,
            "max_verify_loops": settings.max_verify_loops,
        },
        "limits": {"runs_per_ip_per_hour": settings.runs_per_ip_per_hour,
                   "max_question_chars": settings.max_question_chars},
    }


@app.post("/api/runs", response_model=RunSummary, status_code=201)
async def create_run(body: CreateRun, req: Request) -> RunSummary:
    if not settings.llm_api_key:
        raise HTTPException(503, "LLM is not configured on this server")
    limiter.check(client_ip(req))
    d = await runs(req).create(body.question)
    return RunSummary.model_validate(d.model_dump(exclude={"events"}))


@app.get("/api/runs", response_model=list[RunSummary])
async def list_runs(req: Request, ids: str = "") -> list[RunSummary]:
    """Summaries for the given run ids only (the browser keeps its own history).

    There is deliberately no "list everything" endpoint: on a public demo that would expose
    other visitors' questions.
    """
    wanted = [i for i in ids.split(",") if i.isalnum()][:50]
    out = []
    for rid in wanted:
        d = await runs(req).get(rid)
        if d:
            out.append(RunSummary.model_validate(d.model_dump(exclude={"events"})))
    return out


@app.get("/api/runs/{run_id}", response_model=RunDetail)
async def get_run(run_id: str, req: Request) -> RunDetail:
    d = await runs(req).get(run_id)
    if d is None:
        raise HTTPException(404, "run not found")
    return d


@app.post("/api/runs/{run_id}/plan", response_model=RunSummary)
async def approve_plan(run_id: str, body: PlanEdit, req: Request) -> RunSummary:
    try:
        d = await runs(req).approve(run_id, body.subquestions[: settings.max_subquestions])
    except KeyError:
        raise HTTPException(404, "run not found") from None
    except ValueError as e:
        raise HTTPException(409, str(e)) from None
    return RunSummary.model_validate(d.model_dump(exclude={"events"}))


@app.get("/api/runs/{run_id}/events")
async def run_events(run_id: str, req: Request):
    if await runs(req).get(run_id) is None:
        raise HTTPException(404, "run not found")
    last = req.headers.get("last-event-id")
    after = int(last) if last and last.isdigit() else int(req.query_params.get("after", -1))

    async def gen():
        async for e in runs(req).subscribe(run_id, after):
            if await req.is_disconnected():
                break
            yield {"id": str(e.seq), "event": "message", "data": json.dumps(e.model_dump(mode="json"))}
        yield {"event": "end", "data": "{}"}

    return EventSourceResponse(gen(), ping=15)
