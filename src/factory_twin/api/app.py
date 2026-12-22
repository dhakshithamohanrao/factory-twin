"""Web API of the twin: the current view, live updates and the planner's decisions."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from factory_twin.twin.service import NotPossible, TwinService


class Approval(BaseModel):
    planner: str | None = None
    """Leave out to take the recommended plan."""


class Breakdown(BaseModel):
    estimate: float = Field(default=240, gt=0, le=1440)


class NewShift(BaseModel):
    seed: int | None = Field(default=None, ge=0)


def create_app(twin: TwinService, dashboard: Path | None = None) -> FastAPI:
    app = FastAPI(title="Factory twin", description=__doc__ or "")

    @app.exception_handler(NotPossible)
    async def not_possible(_: Request, error: NotPossible) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=409)

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"ok": True}

    @app.get("/api/state")
    def state() -> dict[str, Any]:
        return twin.view()

    @app.get("/api/stream")
    async def stream(request: Request) -> StreamingResponse:
        async def updates() -> AsyncIterator[str]:
            seen = -1
            while not await request.is_disconnected():
                if twin.version != seen:
                    view = await asyncio.to_thread(twin.view)
                    seen = view["version"]
                    yield f"data: {json.dumps(view)}\n\n"
                await asyncio.sleep(0.5)

        return StreamingResponse(updates(), media_type="text/event-stream")

    @app.get("/api/machines/{machine_id}/passport")
    def passport(machine_id: str) -> dict[str, Any]:
        return twin.passport(machine_id)

    @app.get("/api/machines/{machine_id}/history")
    def history(machine_id: str) -> list[dict[str, float]]:
        return twin.history.repairs.get(machine_id, [])

    @app.post("/api/proposals/{proposal_id}/approve")
    def approve(proposal_id: str, approval: Approval) -> dict[str, Any]:
        plan = twin.approve(proposal_id, approval.planner)
        return {"planner": plan.planner, "version": plan.version}

    @app.post("/api/proposals/{proposal_id}/reject")
    def reject(proposal_id: str) -> dict[str, Any]:
        twin.reject(proposal_id)
        return {"ok": True}

    @app.post("/api/machines/{machine_id}/break")
    def break_machine(machine_id: str, breakdown: Breakdown) -> dict[str, Any]:
        twin.break_machine(machine_id, breakdown.estimate)
        return {"ok": True}

    @app.post("/api/shift")
    def new_shift(shift: NewShift) -> dict[str, Any]:
        twin.new_shift(shift.seed)
        return {"ok": True}

    if dashboard and dashboard.exists():
        app.mount("/", StaticFiles(directory=dashboard, html=True))
    return app
