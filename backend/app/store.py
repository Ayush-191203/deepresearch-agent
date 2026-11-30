"""Run persistence (SQLite by default). One JSON blob per run keeps the schema trivial."""

from __future__ import annotations

import json

import aiosqlite

from .config import get_settings
from .models import RunDetail, RunSummary

_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  id TEXT PRIMARY KEY,
  created_at TEXT NOT NULL,
  status TEXT NOT NULL,
  data TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS runs_created ON runs(created_at DESC);
"""


class RunStore:
    def __init__(self, path: str | None = None):
        self.path = path or str(get_settings().data_dir / "runs.sqlite")
        self._db: aiosqlite.Connection | None = None

    async def open(self) -> None:
        self._db = await aiosqlite.connect(self.path)
        await self._db.executescript(_SCHEMA)
        # runs interrupted by a restart can't continue: mark them failed (awaiting_approval can resume)
        await self._db.execute(
            "UPDATE runs SET status='failed', "
            "data=json_set(data, '$.status', 'failed', '$.error', 'The server restarted during this run.') "
            "WHERE status IN ('planning','researching','writing')"
        )
        await self._db.commit()

    async def close(self) -> None:
        if self._db:
            await self._db.close()

    async def save(self, run: RunDetail) -> None:
        assert self._db
        data = run.model_dump(mode="json")
        data["events"] = [e for e in data["events"] if e["type"] != "token"]
        await self._db.execute(
            "INSERT INTO runs(id, created_at, status, data) VALUES(?,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET status=excluded.status, data=excluded.data",
            (run.id, run.created_at, run.status.value, json.dumps(data)),
        )
        await self._db.commit()

    async def get(self, run_id: str) -> RunDetail | None:
        assert self._db
        async with self._db.execute("SELECT data FROM runs WHERE id=?", (run_id,)) as cur:
            row = await cur.fetchone()
        return RunDetail.model_validate_json(row[0]) if row else None

    async def list(self, limit: int = 50) -> list[RunSummary]:
        assert self._db
        async with self._db.execute("SELECT data FROM runs ORDER BY created_at DESC LIMIT ?", (limit,)) as cur:
            rows = await cur.fetchall()
        return [RunSummary.model_validate_json(r[0]) for r in rows]
