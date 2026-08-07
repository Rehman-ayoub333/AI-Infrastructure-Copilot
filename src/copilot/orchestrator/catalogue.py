"""What the REST routes ask for — T-33.

This module exists so `api/routes.py` can stay thin. Every function here is a
plain call over Settings and Store, testable without an HTTP client, and the
route above it is a two-line adapter that maps a None to a 404.

If you find yourself adding an `if` to a route, the branch belongs here.
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import structlog

from copilot.attribution.context import AttributionBuilder
from copilot.config import Settings
from copilot.store import Store

log = structlog.get_logger(__name__)

BENCH_RESULTS_DIR = Path("bench/results")

#: job_2 FIRST. It is the negative control and showing it is a feature, not an
#: afterthought -- see routes.list_jobs.
JOB_ORDER = ("job_2", "job_1", "job_3", "job_4")

JOB_NOTES = {
    "job_2": "Negative control -- worker 5 is ~8.5% slower for the entire run and "
    "is NOT a straggler. We stay silent. Watch the baseline phase.",
    "job_1": "The hero case. Worker 0 degrades from its own baseline at t=600s; "
    "worker 6 spikes loudly around t=1800s.",
    "job_3": "Multiple stragglers.",
    "job_4": "Multiple stragglers; may fluctuate.",
}


def list_jobs(settings: Settings) -> list[dict[str, Any]]:
    """Jobs present on disk, control first. Absent files are omitted rather
    than offered and then failing when clicked."""
    out: list[dict[str, Any]] = []
    for job in JOB_ORDER:
        path = settings.minibatch_dir / f"{job}_norm.csv"
        if not path.exists():
            continue
        out.append(
            {
                "job_id": job,
                "note": JOB_NOTES.get(job, ""),
                "is_control": job == "job_2",
            }
        )
    return out


def reserve_run(settings: Settings, job: str, seed: int, speed: float) -> dict[str, Any]:
    """Validate a run request and mint its id.

    Deliberately does NOT start anything: the WebSocket drives the run, and a
    route that kicked off a background task would leave the socket racing
    against a stream that had already begun.
    """
    return {
        "run_id": f"run-{uuid.uuid4().hex[:8]}",
        "job_id": job,
        "seed": seed,
        "speed": speed,
        "connect": "/ws/stream",
    }


def recent_incidents(store: Store, limit: int = 50) -> list[dict[str, Any]]:
    """Anomalies from previous runs, newest first.

    Returns [] when the table does not exist yet rather than raising: a console
    opened before the first run should render an empty list, not an error toast.
    """
    try:
        rows = store.raw(
            "SELECT anomaly_id, detected_ts, job_id, suspect_rank, anomaly_class, summary "
            "FROM anomalies ORDER BY detected_ts DESC LIMIT ?",
            [limit],
        )
    except Exception as e:
        log.debug("incidents.unavailable", error=str(e))
        return []
    return [
        {
            "anomaly_id": r[0],
            "detected_ts": r[1],
            "job_id": r[2],
            "suspect_rank": r[3],
            "anomaly_class": r[4],
            "summary": r[5],
        }
        for r in rows
    ]


def latest_benchmark_path() -> Path | None:
    """Newest bench result on disk, or None."""
    if not BENCH_RESULTS_DIR.exists():
        return None
    results = sorted(BENCH_RESULTS_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime)
    return results[-1] if results else None


def attribution_for(store: Store, settings: Settings, worker_name: str) -> dict[str, Any] | None:
    """Substrate B context for one instance, or None if it is not in the trace.

    The returned dict carries `provenance` and `caveat` straight from the model.
    A console drill-down that showed machine-level context WITHOUT the "no join
    key to Substrate A" caveat would be R-05 leaking through the debug endpoint.
    """
    if not store.has_attribution():
        return None
    try:
        context = AttributionBuilder(store, settings).build(worker_name)
    except KeyError:
        return None
    return context.model_dump(mode="json")
