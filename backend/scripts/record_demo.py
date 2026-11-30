"""Record a real run through the HTTP API and save it as the frontend's demo fixture.

    uv run python -m scripts.record_demo "question" ../frontend/static/demo/run.json [--api http://localhost:8000]

The fixture is the server's exact event stream (including streamed tokens), so the demo
replays a genuine run — nothing is hand-edited.
"""

from __future__ import annotations

import argparse
import json
import time

import httpx


def wait_for(client: httpx.Client, api: str, rid: str, statuses: set[str], timeout: float = 600) -> dict:
    t0 = time.time()
    while time.time() - t0 < timeout:
        d = client.get(f"{api}/api/runs/{rid}").json()
        if d["status"] in statuses:
            return d
        time.sleep(1.5)
    raise TimeoutError(statuses)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("out")
    ap.add_argument("--api", default="http://localhost:8000")
    a = ap.parse_args()
    with httpx.Client(timeout=60) as c:
        rid = c.post(f"{a.api}/api/runs", json={"question": a.question}).raise_for_status().json()["id"]
        print("run", rid)
        d = wait_for(c, a.api, rid, {"awaiting_approval", "failed"})
        print("plan:", *[p["question"] for p in d["plan"]], sep="\n  ")
        c.post(f"{a.api}/api/runs/{rid}/plan", json={"subquestions": d["plan"]}).raise_for_status()
        d = wait_for(c, a.api, rid, {"done", "failed"})
        print("status", d["status"], "latency", d["latency_s"], "cost", d["cost_usd"], "events", len(d["events"]))
        if d["status"] != "done":
            raise SystemExit(d.get("error"))
    fixture = {
        "recorded_at": d["created_at"],
        "question": d["question"],
        "latency_s": d["latency_s"],
        "usage": d["usage"],
        "events": d["events"],
    }
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(fixture, f, separators=(",", ":"))
    print("saved", a.out)


if __name__ == "__main__":
    main()
