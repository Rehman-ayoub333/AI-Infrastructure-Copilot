"""REST endpoints — T-33.

EVERY ROUTE HERE IS THIN. They look up, serialise, and map an exception to a
status code. Not one of them computes anything: the moment a route does real
work, that work can only be exercised through an HTTP client, and the thing you
most need to debug at 2am becomes the thing you cannot call directly.

The run itself is driven over the WebSocket (`ws.py`), not by these routes.
`POST /api/run` exists to validate the request and reserve the run, so that a
bad job name fails with a 404 immediately rather than as an ERROR envelope three
seconds into a stream.
"""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from copilot.api.startup import REQUIRED_JOBS
from copilot.orchestrator import catalogue

router = APIRouter(prefix="/api")


@router.get("/jobs")
async def list_jobs(request: Request) -> list[dict[str, Any]]:
    """Substrate A jobs for the console's picker.

    `job_2` is FIRST. Being able to show the console sitting quietly with
    nothing wrong is a real answer to "what is your false positive rate?", it
    costs nothing to offer, and putting the negative control at the top of the
    list is a small act of confidence.
    """
    return catalogue.list_jobs(request.app.state.settings)


@router.post("/run")
async def start_run(request: Request, job: str, seed: int = 1337, speed: float = 60.0) -> dict:
    """Validate and reserve a run. The WebSocket streams it."""
    if job not in REQUIRED_JOBS:
        raise HTTPException(status_code=404, detail=f"unknown job {job!r}")
    return catalogue.reserve_run(request.app.state.settings, job, seed, speed)


@router.get("/incidents")
async def list_incidents(request: Request, limit: int = 50) -> list[dict[str, Any]]:
    """Past anomalies for the artifact view."""
    return catalogue.recent_incidents(request.app.state.store, limit)


@router.get("/bench/latest")
async def latest_benchmark() -> dict:
    """Most recent benchmark results, so the console can render the table live
    instead of relying on a static screenshot in the deck."""
    path = catalogue.latest_benchmark_path()
    if path is None:
        raise HTTPException(
            status_code=404,
            detail="no benchmark results yet -- run `make bench`",
        )
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise HTTPException(status_code=500, detail=f"unreadable benchmark: {e}") from e


@router.get("/attribution/{worker_name}")
async def attribution(request: Request, worker_name: str) -> dict[str, Any]:
    """Substrate B context for one instance. Debug + console drill-down."""
    context = catalogue.attribution_for(
        request.app.state.store, request.app.state.settings, worker_name
    )
    if context is None:
        raise HTTPException(status_code=404, detail=f"no attribution for {worker_name!r}")
    return context
