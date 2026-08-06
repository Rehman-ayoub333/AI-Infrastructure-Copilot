"""REST endpoints.

TODO T-27: implement.
"""

from __future__ import annotations

from fastapi import APIRouter

router = APIRouter(prefix="/api")


@router.get("/scenarios")
async def list_scenarios() -> list[dict]:
    """Available replay scenarios for the console's picker.

    `healthy` must be FIRST. Being able to show the console sitting quietly with
    nothing wrong is a real answer to "what's your false positive rate?" and it
    costs nothing to offer.
    """
    raise NotImplementedError("T-27")


@router.post("/run")
async def start_run(scenario: str, seed: int = 1337, speed: float = 60.0) -> dict:
    """Start a scenario run. Returns {run_id, job_id}.

    See docs/API.md section 5. The WebSocket picks up the run and streams it.
    """
    raise NotImplementedError("T-27")


@router.get("/incidents")
async def list_incidents(limit: int = 50) -> list[dict]:
    """Past anomalies + diagnoses."""
    raise NotImplementedError("T-27")


@router.get("/bench/latest")
async def latest_benchmark() -> dict:
    """Most recent benchmark results, so the console can render the table live
    instead of relying on a static screenshot in the deck."""
    raise NotImplementedError("T-27")
