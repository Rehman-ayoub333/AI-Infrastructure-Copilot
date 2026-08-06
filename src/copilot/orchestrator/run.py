"""The run state machine — M-12.

    IDLE -> LOADING -> BASELINE -> DETECTING -> DIAGNOSING -> REPORTING -> COMPLETE

TODO T-31: implement.
"""

from __future__ import annotations

from enum import StrEnum
from typing import TYPE_CHECKING

from copilot.models import Envelope

if TYPE_CHECKING:
    from collections.abc import AsyncIterator


class RunPhase(StrEnum):
    IDLE = "idle"
    LOADING = "loading"
    BASELINE = "baseline"
    DETECTING = "detecting"
    DIAGNOSING = "diagnosing"
    REPORTING = "reporting"
    COMPLETE = "complete"


class RunOrchestrator:
    """Sequences one replay run and emits Envelopes.

    ONE RUN AT A TIME. A second POST /api/run while active returns 409.
    """

    async def run(
        self, job_id: str, seed: int = 1337, speed: float = 60.0
    ) -> AsyncIterator[Envelope]:
        """Drive a full run, yielding envelopes in order.

        PHASES

        LOADING     load job into `samples`; emit SCENARIO_START.

        BASELINE    first `straggler_baseline_windows` windows. Emit SAMPLE
                    only -- detection is deliberately SILENT while per-worker
                    baselines are established (D-22).
                    Emit the phase + progress so the console can render
                    "ESTABLISHING BASELINE - 4/10". This is a demo asset, not
                    a loading spinner: the presenter narrates it.

        DETECTING   windows -> pipeline. On an Anomaly, emit ANOMALY and move
                    to DIAGNOSING without stopping the sample stream.

        DIAGNOSING  agent runs via asyncio.to_thread -- MUST NOT block the loop.
                    Diagnosis takes 5-15 s; if it blocks, the chart freezes at
                    the exact moment a judge is watching and it reads as a
                    crash. Emit DIAGNOSIS when done.

        REPORTING   emit COST (~1/s while active), then RUNBOOK, then
                    GROUND_TRUTH.

        COMPLETE    emit SCENARIO_END.

        INVARIANTS
          - GROUND_TRUTH is emitted AFTER DIAGNOSIS, always. The reveal only
            lands if the answer precedes the confirmation. Asserted in tests.
          - No exception may terminate a run. Every failure degrades to a
            still-demoable state; log and continue.
          - Deterministic under `seed`.
        """
        raise NotImplementedError("T-31")

    async def stop(self) -> None:
        """Idempotent halt."""
        raise NotImplementedError("T-31")
