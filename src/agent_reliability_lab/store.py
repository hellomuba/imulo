"""SQLite persistence for immutable, completed evaluation reports."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


class RunStore:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("""
                CREATE TABLE IF NOT EXISTS runs (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    agent TEXT NOT NULL,
                    suite TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    report TEXT NOT NULL,
                    baseline_id TEXT REFERENCES runs(id),
                    verdict TEXT NOT NULL
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS runs_created ON runs(created_at DESC, id DESC)")

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                yield db
        finally:
            db.close()

    def save(self, report: dict, baseline_id: str | None, gate: dict) -> dict:
        run_id = str(uuid4())
        created = datetime.now(timezone.utc).isoformat()
        with self.connect() as db:
            db.execute("INSERT INTO runs VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (
                run_id, created, report["agent"], report["suite"],
                json.dumps(report["summary"], allow_nan=False),
                json.dumps(report, allow_nan=False), baseline_id,
                json.dumps(gate, allow_nan=False),
            ))
        return {"id": run_id, "created_at": created, "baseline_id": baseline_id, "gate": gate, "report": report}

    def get(self, run_id: str) -> dict | None:
        with self.connect() as db:
            row = db.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
        if row is None:
            return None
        return {"id": row["id"], "created_at": row["created_at"], "baseline_id": row["baseline_id"],
                "gate": json.loads(row["verdict"]), "report": json.loads(row["report"])}

    def list(self, limit: int = 50, offset: int = 0) -> list[dict]:
        with self.connect() as db:
            rows = db.execute("""
                SELECT id, created_at, agent, suite, summary, baseline_id, verdict
                FROM runs ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?
            """, (limit, offset)).fetchall()
        return [{"id": r["id"], "created_at": r["created_at"], "agent": r["agent"], "suite": r["suite"],
                 "summary": json.loads(r["summary"]), "baseline_id": r["baseline_id"],
                 "gate": json.loads(r["verdict"])} for r in rows]
