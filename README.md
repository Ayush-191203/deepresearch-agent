<div align="center">

# DeepResearch Agent

**A multi-agent research system that plans, searches in parallel, verifies every claim, and writes a cited report.**

[![CI](https://github.com/Ayush-191203/deepresearch-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/Ayush-191203/deepresearch-agent/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-1.2-1C3C3C)
![SvelteKit](https://img.shields.io/badge/SvelteKit-3-FF3E00?logo=svelte&logoColor=white)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

**[Live demo](https://deepresearch-agent-3qiy.onrender.com)** · [Recorded run (no wait)](https://deepresearch-agent-3qiy.onrender.com/run/demo) · [Eval results](#evaluation) · [Architecture](#architecture)

<img src="docs/demo.gif" alt="Demo: approve the plan, watch parallel researchers and the verifier stream live, then click citations in the report" width="860" />

</div>

> **Free-tier note:** the API sleeps when idle. The first live run after a quiet period waits ~50 s while it wakes (the UI shows progress). The **recorded run** — a real run replayed — works instantly.

## What it does

1. **Plan:** a planner splits your question into 3–6 focused, searchable sub-questions.
2. **You approve:** the graph pauses (LangGraph `interrupt`) so you can edit, reorder or delete sub-questions *before* anything is searched.
3. **Research in parallel:** one researcher per sub-question (LangGraph `Send` fan-out) searches the web, reads the most credible pages, and extracts atomic claims, each with a **verbatim quote**.
4. **Verify:** a deterministic gate drops any quote that does not appear verbatim in the fetched page; an LLM critic then checks *claim ⇐ quote* entailment. Sub-questions with too little verified evidence get a rewritten query and one bounded re-research loop.
5. **Write:** the writer may only use verified claims; a post-check removes any citation marker that doesn't resolve to a real source.

Everything streams to the UI over SSE: each agent's status, tool calls, sources (with credibility), claim verdicts, token-by-token writing, and live cost/token counters.

## Evaluation

20 hand-labelled research questions ([`eval/dataset.json`](backend/eval/dataset.json)) across regulation (EU AI Act, GDPR, DORA, DPDP, RBI, SEBI, PCI DSS, Basel III), retrieval/IR research (RAG, BM25, RRF, HNSW, ColBERT, Self-RAG, CRAG) and Indian fintech. Each has 3–4 required key points. Runs use the full agent with the plan auto-approved (no human edits).

| Metric (20/20 runs completed) | Result |
|---|---|
| **Faithfulness:** cited sentences fully supported by the quotes they cite | **95%** (100% supported or partially supported) |
| **Coverage:** labelled key points stated in the report | **71%** |
| Sentences carrying a citation | 89% |
| Invalid citation markers after post-check | 0 |
| Extracted quotes rejected by the verbatim gate | 2% |
| Runs where the critic triggered re-research | 13 / 20 |
| Cost per run (mean, at paid list price*) | **$0.013** |
| Latency p50 / p95 (after plan approval) | 45 s / 75 s |
| Tokens per run (mean) · sources read | 19.4 k · 8.1 |

<sub>Agent `gemini-3.5-flash-lite` · judge `gemini-3.1-flash-lite` · search DuckDuckGo · 2026-11-30. Full per-question table: [`RESULTS.md`](backend/eval/results/RESULTS.md); raw runs in [`results/raw/`](backend/eval/results/raw). *Computed from token counts at Google's list price; on the Gemini free tier the actual cost is $0.</sub>

**How it's measured.** *Coverage*: an LLM judge checks each labelled key point against the report (strict: vague mentions don't count). *Faithfulness*: every cited sentence is judged against the verbatim quotes of the sources it cites — not against the judge's own knowledge. Citation and quote metrics are deterministic. `make eval` re-runs everything; `make eval-rescore` re-judges the saved runs (e.g. `EVAL_JUDGE_MODEL=gemini-3-flash-preview` for a stronger judge).

**What the numbers say (honestly).**
- Faithfulness is high because the writer only sees verified, quoted evidence — the architecture, not prompting, does the work.
- Most coverage misses are **provenance facts** ("proposed by X in 2009", "published March 2022"): the planner rarely asks *who/when* sub-questions. Adding a provenance sub-question is the obvious next fix.
- The Flash-Lite **critic rejected 0 claims** outright (it downgrades to "partial" instead); all hard rejections came from the deterministic verbatim-quote gate. A stronger verifier model is a cheap upgrade.
- Caveats: the judge is a small model from the same family (the free-tier quota of Gemini 3 Flash — 20 requests/day — couldn't judge 20 runs); key points were written by me; web results change over time, so re-runs will differ slightly.

## Architecture

```mermaid
flowchart LR
  subgraph Browser
    UI["SvelteKit static UI<br/>(Render static site)"]
  end
  subgraph API["FastAPI (Render free web service, Docker)"]
    R[REST + SSE endpoints] --> RM[RunManager<br/>background tasks + event log]
    RM --> G[LangGraph runtime]
    G --> CK[(SQLite checkpoints<br/>Postgres optional)]
    RM --> RS[(SQLite run store)]
    G --> C[TTL cache<br/>Redis optional]
  end
  UI -- "POST /api/runs · /plan" --> R
  R -- "SSE: typed events" --> UI
  G -- search --> S[DuckDuckGo<br/>Tavily optional]
  G -- fetch + extract --> W[Web pages<br/>httpx + trafilatura]
  G -- "OpenAI-compatible API" --> L[Gemini 3.5 Flash-Lite<br/>fallback 3.1 Flash-Lite]
```

### Agent graph

```mermaid
flowchart TD
  START((start)) --> P[Planner<br/>3–6 sub-questions]
  P --> H{{Human review<br/>interrupt → edit plan}}
  H -- "Send × N" --> R1[Researcher q1] & R2[Researcher q2] & R3[Researcher qN]
  R1 & R2 & R3 --> C[Critic / verifier<br/>dedupe · verbatim gate · entailment]
  C -- "thin evidence & loop < 2 & budget ok<br/>Send × k (rewritten queries)" --> RR[Researcher re-run]
  RR --> C
  C -- otherwise --> W[Writer<br/>verified claims only · citation post-check]
  W --> END((end))
```

| Node | Inputs → outputs | Guards |
|---|---|---|
| Planner | question → `Plan` (Pydantic) | max sub-questions, dedupe |
| Human review | plan → edited plan | validated + truncated server-side |
| Researcher | sub-question → sources, `Evidence{claim, quote, source}` | ≤3 pages, 6 k chars/page, injection sanitiser, quote must be verbatim |
| Critic | pending evidence → verdicts, re-queries | fail-closed on verifier errors, ≤2 loops, token/tool budgets |
| Writer | verified evidence → Markdown report | citations must resolve, no LaTeX/HTML, sanitised on render |

## Screenshots

| Home — live 3D agent network | Plan approval (human-in-the-loop) |
|---|---|
| ![Home](docs/screenshots/home-desktop-dark.png) | ![Plan approval](docs/screenshots/plan-desktop-light.png) |
| **Mission control: agents light up as they work** | **Report with citation preview** |
| ![Trace](docs/screenshots/trace-desktop-dark.png) | ![Citations](docs/screenshots/report-desktop-dark.png) |

<p align="center"><img src="docs/screenshots/home-mobile-dark.png" width="230" alt="Mobile home" /> &nbsp; <img src="docs/screenshots/trace-mobile-dark.png" width="230" alt="Mobile mission control" /> &nbsp; <img src="docs/screenshots/report-mobile-dark.png" width="230" alt="Mobile citation sheet" /></p>

## Tech stack

| Layer | Choice |
|---|---|
| Agents | LangGraph 1.2 (`interrupt`, `Send`, checkpointer, custom stream events) |
| LLM | Gemini 3.5 Flash-Lite via an OpenAI-compatible adapter (any provider by env var) |
| API | FastAPI, Pydantic v2, SSE (`sse-starlette`), structlog JSON logs |
| Retrieval | DuckDuckGo (keyless) or Tavily · httpx · trafilatura extraction |
| State | SQLite checkpoints + run store (Postgres / Redis optional via env) |
| UI | SvelteKit 3 (static + SPA fallback), Svelte 5 runes, Tailwind 4, Three.js (lazy-loaded 3D agent network), marked + DOMPurify |
| Quality | pytest (offline fakes), ruff, svelte-check, GitHub Actions, Playwright screenshots, Lighthouse |
| Deploy | Render Blueprint: Docker web service + static site, $0 hosting |

## Key design decisions & trade-offs

- **Verbatim-quote gate before LLM verification.** Asking a model "is this claim supported?" is cheap to fool if the quote itself is invented. Every extracted quote must appear (normalised) in the page the researcher actually fetched. This deterministic check costs nothing, and it rejects the model's paraphrased or fabricated quotes before the critic sees them (rate reported in the eval).
- **Fail closed.** If the verifier errors or skips an item, that claim is excluded rather than trusted. The writer only sees `supported` / `partial` evidence; invalid `[n]` markers are stripped after generation.
- **Human-in-the-loop as a real graph interrupt.** The plan pause is a LangGraph `interrupt()` persisted by the checkpointer, so approval works across requests (and restarts, with Postgres). A race between "checkpoint flushed" and "resume" was caught by tests and fixed by awaiting the paused task under a per-run lock.
- **Thin LLM adapter instead of LiteLLM.** All target providers speak the OpenAI wire format; a ~150-line adapter (retries, fallback model, JSON-schema validation with one repair turn, streaming, cost tracking) keeps the container at ~120 MB RSS, well inside Render's 512 MB.
- **Cheap model everywhere, a different model as judge.** Flash-Lite runs every agent step (≈1 cent per run at list price, $0 on the free tier). The eval judge is a *different* model with fallback disabled, so every score in a run comes from the same judge; a stronger judge is one env var away.
- **3D that never costs a first paint.** The agent network is Three.js, loaded only after the visitor's first real input (pointer, touch, key or wheel), shaders compiled with `compileAsync`, paused off-screen, skipped on software-only GPUs and for `prefers-reduced-motion` (a static SVG of the same network is shown instead). Glass panels avoid `backdrop-filter`, which would re-blur every animation frame.
- **One reducer for live, reload and demo.** The UI is event-sourced: the same `apply(event)` renders a live SSE stream, a reloaded run, and the recorded demo (which pauses at plan approval just like a live run).
- **Privacy on a public demo.** There is no "list all runs" endpoint; the browser keeps its own history and can only fetch runs by id.
- **Free-tier trade-off.** SQLite on Render's ephemeral disk means server-side run history resets on restart (interrupted runs are marked failed, never left spinning; your browser keeps its own history). `DATABASE_URL` moves LangGraph checkpoints to Postgres and `REDIS_URL` shares the search/fetch cache; the run store itself is SQLite-only today (see future work).

### Security & cost controls

**Abuse & cost:** per-IP (5/h, keyed on the proxy-appended address so it can't be spoofed via `X-Forwarded-For`) and global daily (30/day) run limits · ≤4 live streams per IP · question length cap · budgets checked before every research step (≤6 sub-questions, 30 tool calls, 120 k tokens) plus a 7-minute run timeout.

**Untrusted web content:** the fetcher is SSRF-safe (http(s) on ports 80/443 only, every address the host resolves to must be public, redirects re-checked per hop, 1.5 MB / 20 s cap per page) · search hits must be http(s), relevant to the query and not on an adult/piracy blocklist · page text is wrapped in `<untrusted_source>` tags with known injection phrases neutralised (count shown in the UI) · LLM Markdown is sanitised with DOMPurify (no scripts, images, iframes, forms or non-http links) · strict Content-Security-Policy on the site · CORS locked to the UI origin.

**Secrets:** none in the repo — `.env` is git-ignored and keys live only in Render's environment settings.

## Run locally

```bash
git clone https://github.com/Ayush-191203/deepresearch-agent && cd deepresearch-agent
cp .env.example .env              # add GEMINI_API_KEY (free: aistudio.google.com/apikey)
make install                      # uv + npm
make api                          # terminal 1 → http://localhost:8000
make web                          # terminal 2 → http://localhost:5173
```

No `make`? Run the commands inside the [Makefile](Makefile) directly, or `docker compose up --build`.
Tests need no keys: `cd backend && uv run pytest` (the graph runs against a fake LLM and fake web tools).

## Deploy on Render (free)

1. Fork / push this repo to GitHub.
2. Render dashboard → **New → Blueprint** → select the repo. [`render.yaml`](render.yaml) creates:
   - `deepresearch-api`: Docker web service (free), health check `/health`
   - `deepresearch-agent`: static site with SPA rewrite and immutable caching for hashed assets
3. Enter `GEMINI_API_KEY` and `TAVILY_API_KEY` when prompted → **Apply**. Tavily's free tier (1,000 searches/month) is needed in the cloud: keyless search engines block or return junk to datacenter IPs (locally, keyless DuckDuckGo works).
4. If Render gives your services different URLs, update `CORS_ORIGINS` (API) and `VITE_API_URL` (static site) and redeploy.

## Project structure

```
backend/
  app/graph/      nodes.py (planner, review, researcher, critic, writer) · build.py · prompts.py
  app/tools/      web.py (search/fetch/cache) · text.py (quote + citation checks) · credibility.py · guards.py
  app/            main.py (API) · runner.py (runs + SSE fan-out) · llm.py (adapter) · store.py · models.py
  eval/           dataset.json · run_eval.py · results/RESULTS.md
  tests/          34 offline tests with fakes: graph + HITL resume, API/SSE, citation & quote checks,
                  injection sanitiser, search filters, SSRF rules, rate-limit spoofing, restart recovery
frontend/
  src/lib/        run.svelte.ts (event reducer) · components/ (Timeline, PlanEditor, ReportView, ...)
  src/routes/     / (ask) · /run/[id] (plan → trace → report)
  static/demo/    recorded real run used by "Try demo"
```

## Limitations & future work

- **Search quality is the ceiling.** Keyless search works from a home connection but is blocked from cloud IPs (on Render it returned nothing — or unrelated, unsafe pages, now filtered by a blocklist + relevance gate), so the deployed demo uses Tavily. The published eval ran locally with DuckDuckGo.
- **Credibility scoring is heuristic** (domain lists, institutional TLDs, HTTPS) — transparent but shallow. Next: cross-source agreement and publication dates.
- **The judge is an LLM.** Coverage/faithfulness are LLM-judged against hand-written key points; treat them as indicative, and see the per-question table for what was missed.
- **Single-process runtime.** Run state and SSE fan-out live in one worker (fine for the free tier). Horizontal scaling would need a Postgres run store + Redis pub/sub for events.
- Next: PDF ingestion as a source type, per-claim confidence in the report, and Langfuse/OTel export of the existing span events.

---

Personal project by **[Ayush Tikone](https://www.linkedin.com/in/ayushtikone19)** — built independently of my employment, on public web data only. MIT licensed.
