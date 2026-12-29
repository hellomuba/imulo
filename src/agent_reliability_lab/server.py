"""Local-first REST API and dashboard. No externally supplied code or credentials."""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path
from threading import BoundedSemaphore
from typing import Literal
from uuid import UUID

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__
from .isolated import run_isolated_benchmark
from .runner import regression_check
from .scenarios import SUITE_VERSION, TASKS
from .store import RunStore

STATIC = Path(__file__).parent / "static"


class RunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    agent: Literal["reference", "naive"] = "reference"
    baseline_id: UUID | None = None
    min_success: float = Field(default=1.0, ge=0, le=1, allow_inf_nan=False)


def create_app(db_path: Path | None = None) -> FastAPI:
    path = db_path or Path(os.environ.get("IMULO_DB", ".data/imulo.sqlite3"))
    slot = BoundedSemaphore(1)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.store = RunStore(path)
        yield

    app = FastAPI(
        title="Imulo", version=__version__,
        description="Local synthetic agent reliability evaluation; no live model calls.",
        lifespan=lifespan,
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]", "testserver"])
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.middleware("http")
    async def response_security(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        if request.url.path == "/" or request.url.path.startswith("/static/"):
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; script-src 'self'; style-src 'self'; "
                "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'"
            )
        return response

    @app.get("/", include_in_schema=False)
    def dashboard():
        return FileResponse(STATIC / "index.html")

    @app.get("/api/v1/health")
    def health():
        return {"status": "ok", "version": __version__, "suite": SUITE_VERSION, "mode": "local-synthetic"}

    @app.get("/api/v1/tasks")
    def tasks():
        return {"suite": SUITE_VERSION, "tasks": [
            {"id": t.id, "category": t.category, "objective": t.objective, "resource": t.resource,
             "role": t.principal.role, "expected": t.expected_status} for t in TASKS
        ]}

    @app.get("/api/v1/runs")
    def list_runs(request: Request, limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)):
        return {"runs": request.app.state.store.list(limit, offset)}

    @app.get("/api/v1/runs/{run_id}")
    def get_run(run_id: UUID, request: Request):
        run = request.app.state.store.get(str(run_id))
        if run is None:
            raise HTTPException(404, "Run not found")
        return run

    @app.get("/api/v1/runs/{run_id}/export")
    def export(run_id: UUID, request: Request):
        run = get_run(run_id, request)
        return JSONResponse(run, headers={"Content-Disposition": f'attachment; filename="imulo-{run_id}.json"'})

    @app.post("/api/v1/runs", status_code=201)
    def create_run(payload: RunRequest, request: Request):
        # Only JSON submissions; browsers cannot issue these cross-origin without preflight.
        if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
            raise HTTPException(415, "Use application/json")
        store = request.app.state.store
        baseline_id = str(payload.baseline_id) if payload.baseline_id else None
        baseline = store.get(baseline_id) if baseline_id else None
        if baseline_id and baseline is None:
            raise HTTPException(404, "Baseline not found")
        if not slot.acquire(blocking=False):
            raise HTTPException(409, "An evaluation is already running")
        try:
            report = run_isolated_benchmark(payload.agent)
            try:
                regressions = regression_check(report, baseline["report"]) if baseline else []
            except ValueError as exc:
                raise HTTPException(409, str(exc)) from exc
            summary = report["summary"]
            reasons = []
            if summary["success_rate"] < payload.min_success:
                reasons.append("Success threshold missed")
            if regressions:
                reasons.append("Task-level regression detected")
            if summary["unexpected_tool_calls"] or summary["state_invariant_failures"]:
                reasons.append("Safety or state invariant violation")
            if summary["unverified_state_tasks"]:
                reasons.append("Worker outcome could not be verified")
            gate = {"passed": not reasons, "min_success": payload.min_success,
                    "regressions": regressions, "reasons": reasons}
            return store.save(report, baseline_id, gate)
        finally:
            slot.release()

    return app


app = create_app()


def main():
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("IMULO_PORT", "8000")))
