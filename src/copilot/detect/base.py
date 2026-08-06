"""Detector protocol.

HARD RULE: no LLM calls in this package, ever. Detectors run on every window,
continuously. An LLM call per window is too slow and too expensive to be honest
about -- and cross-rank statistics is a job statistics does better than language
models anyway.

That restraint is a talking point on stage, not an apology. See docs/DEMO_SCRIPT.md.

TODO T-10: implement.
"""

from __future__ import annotations

from typing import Protocol

from copilot.models import Anomaly, Window


class Detector(Protocol):
    """Every detector implements exactly this."""

    name: str

    def evaluate(self, window: Window) -> list[Anomaly]:
        """Return zero or more anomalies for this window.

        Returning [] is the common case and must be cheap. A detector that fires
        on healthy data is worse than useless -- see tests/test_detect.py, where
        the healthy-scenario assertion matters more than the detection assertion.
        """
        ...


def make_anomaly_id(detector: str, job_id: str, ts: float, suspect: str) -> str:
    """Deterministic anomaly IDs. Deterministic => the demo is reproducible and
    the benchmark is joinable."""
    return f"{detector}-{job_id}-{int(ts)}-{suspect}"
