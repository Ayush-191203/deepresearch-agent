import json

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.graph.build import build_graph
from app.llm import set_llm

from .fakes import FakeLLM


async def _run(graph, inp, cfg):
    events = []
    async for mode, chunk in graph.astream(inp, cfg, stream_mode=["custom", "updates"]):
        events.append((mode, chunk))
    return events


async def test_graph_interrupts_for_plan_then_completes(fake_llm, fake_tools):
    g = build_graph(InMemorySaver())
    cfg = {"configurable": {"thread_id": "t1"}}
    ev = await _run(g, {"question": "What is the NIST AI RMF and when was it released?"}, cfg)
    assert any(m == "updates" and "__interrupt__" in c for m, c in ev)
    assert fake_tools.calls == []  # nothing is researched before human approval

    plan = (await g.aget_state(cfg)).values["plan"]
    ev = await _run(g, Command(resume=plan[:1]), cfg)  # user deletes a sub-question
    state = (await g.aget_state(cfg)).values
    assert [s["id"] for s in state["plan"]] == ["q1"]
    assert sum(1 for c in fake_tools.calls if c[0] == "search") == 1

    assert len(state["sources"]) == 2  # deduplicated + scored
    types = {c["type"] for m, c in ev if m == "custom"}
    assert {"node_start", "tool_call", "source", "evidence", "verdict", "token", "usage", "guard"} <= types

    rep = state["report"]
    assert "[9]" not in rep["markdown"] and rep["dropped_citations"] == 1
    assert rep["sources"][0]["domain"] == "nist.gov"
    assert state["usage"]["llm_calls"] >= 4


async def test_hallucinated_quote_is_rejected(fake_tools):
    set_llm(FakeLLM(hallucinate=True))
    try:
        g = build_graph(InMemorySaver())
        cfg = {"configurable": {"thread_id": "t2"}}
        await _run(g, {"question": "Is the NIST AI RMF mandatory for companies?"}, cfg)
        plan = (await g.aget_state(cfg)).values["plan"]
        await _run(g, Command(resume=plan), cfg)
        st = (await g.aget_state(cfg)).values
        bad = [e for e in st["evidence"].values() if "mandatory" in e["claim"]]
        assert bad and all(e["verdict"] == "unsupported" and not e["quote_found"] for e in bad)
    finally:
        set_llm(None)


@pytest.fixture
def client(fake_llm, fake_tools):
    from app.main import app

    with TestClient(app) as c:
        yield c


def _events(client, rid, after=-1):
    with client.stream("GET", f"/api/runs/{rid}/events?after={after}") as s:
        for line in s.iter_lines():
            if line.startswith("data:") and line[5:].strip() != "{}":
                e = json.loads(line[5:])
                yield e
                if e["type"] == "run_status" and e["data"]["status"] in ("awaiting_approval", "done", "failed"):
                    return


def test_api_end_to_end(client):
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/", follow_redirects=False).status_code in (302, 307)
    r = client.post("/api/runs", json={"question": "What is the NIST AI RMF and when was it released?"})
    assert r.status_code == 201
    rid = r.json()["id"]

    seen = list(_events(client, rid))
    assert seen[-1]["data"]["status"] == "awaiting_approval"
    plan = client.get(f"/api/runs/{rid}").json()["plan"]
    assert client.post(f"/api/runs/{rid}/plan", json={"subquestions": plan}).status_code == 200
    seen = list(_events(client, rid, after=seen[-1]["seq"]))
    types = {e["type"] for e in seen}
    assert {"source", "evidence", "verdict", "token", "report"} <= types
    assert seen[-1]["data"]["status"] == "done", seen[-1]
    d = client.get(f"/api/runs/{rid}").json()
    assert d["report"]["markdown"].startswith("# NIST")
    assert d["cost_usd"] > 0 and d["latency_s"] is not None
    assert any(x["id"] == rid for x in client.get(f"/api/runs?ids={rid},nope").json())
    assert client.get("/api/runs").json() == []  # no global listing
    assert client.post(f"/api/runs/{rid}/plan", json={"subquestions": plan}).status_code == 409


def test_bad_after_param_is_not_a_500(client):
    r = client.post("/api/runs", json={"question": "What is the NIST AI RMF and when was it released?"})
    rid = r.json()["id"]
    with client.stream("GET", f"/api/runs/{rid}/events?after=abc") as s:
        assert s.status_code == 200
        break_after_first = next(s.iter_lines())
        assert break_after_first is not None


def test_input_validation(client):
    assert client.post("/api/runs", json={"question": "short"}).status_code == 422
    assert client.post("/api/runs", json={"question": "x" * 600}).status_code == 422
