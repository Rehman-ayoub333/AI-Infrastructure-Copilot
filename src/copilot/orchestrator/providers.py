"""Where a Diagnosis comes from — T-31.

Two implementations, both first-class. Neither is a special case of the other
and neither is a hack bolted onto the demo path.

    LiveDiagnosisProvider       calls the model, OFF THE EVENT LOOP
    RecordedDiagnosisProvider   replays demo/recorded_run_job_1_worker_0.json

WHY RECORDED IS NOT A FALLBACK
------------------------------
`agent/fallback.py` already exists and is a different thing: it produces a
deterministic RULE-BASED diagnosis when the model is unreachable, and marks
itself `used_fallback=True` so nobody mistakes a template for reasoning.

A recorded run is the opposite -- it is a REAL model diagnosis, with its real
evidence chain, that simply happened earlier. The demo plays it because the
measured p95 is 63 s against a 30 s stage segment (AI_AGENT_DESIGN section 11b)
and because a conference network is not a dependency worth having.

Both providers emit the same envelope sequence in the same order. The console
cannot tell them apart, and it should not have to: the honesty belongs in the
narration and in SCENARIO_START's `diagnosis_source`, not in a differently
shaped payload the console has to branch on.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Protocol

import structlog

from copilot.agent.diagnose import diagnose
from copilot.config import Settings, get_settings
from copilot.models import Anomaly, AttributionContext, Diagnosis
from copilot.store import Store

log = structlog.get_logger(__name__)

DEFAULT_RECORDING = Path("demo/recorded_run_job_1_worker_0.json")


class DiagnosisProvider(Protocol):
    """Anything that can turn an Anomaly into a Diagnosis without blocking."""

    #: Reported in SCENARIO_START so a viewer can see which path produced the
    #: answer. Never used by the console to change rendering.
    source: str

    async def diagnose(
        self,
        anomaly: Anomaly,
        store: Store,
        attribution: AttributionContext | None = None,
    ) -> Diagnosis: ...


class LiveDiagnosisProvider:
    """Calls the real model in a worker thread.

    `asyncio.to_thread` IS THE WHOLE POINT OF THIS CLASS. The Anthropic SDK call
    is synchronous and blocking, and the diagnosis takes a measured 51-75 s. On
    the event loop that would freeze the sample stream -- and therefore the
    chart -- for over a minute, at the exact moment a judge is watching most
    closely. It would read as a crash, not as thinking.

    This mattered when the budget was believed to be 15 s. At 63 s it is the
    difference between a demo and an incident.
    """

    source = "live"

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    async def diagnose(
        self,
        anomaly: Anomaly,
        store: Store,
        attribution: AttributionContext | None = None,
    ) -> Diagnosis:
        # diagnose() never raises -- it degrades to a fallback Diagnosis -- so
        # there is nothing to catch here and nothing that can kill the run.
        return await asyncio.to_thread(diagnose, anomaly, store, self.settings, attribution)


class RecordedDiagnosisProvider:
    """Replays a previously recorded live run. No network at all.

    Falls back to the LIVE path only if the recording is missing or unreadable,
    and says so in the log. A demo that silently swaps in a rule-based template
    because a file moved is a demo that lies about what it just showed you.
    """

    source = "recorded"

    def __init__(
        self,
        path: Path | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.path = path or DEFAULT_RECORDING
        self._recorded = self._load()

    def _load(self) -> Diagnosis | None:
        if not self.path.exists():
            log.warning("recording.missing", path=str(self.path))
            return None
        try:
            envelope = json.loads(self.path.read_text(encoding="utf-8"))
            return Diagnosis.model_validate(envelope["diagnosis"])
        except (OSError, ValueError, KeyError) as e:
            log.warning("recording.unreadable", path=str(self.path), error=str(e))
            return None

    @property
    def available(self) -> bool:
        return self._recorded is not None

    async def diagnose(
        self,
        anomaly: Anomaly,
        store: Store,
        attribution: AttributionContext | None = None,
    ) -> Diagnosis:
        if self._recorded is None:
            log.warning("recording.falling_back_to_live", anomaly_id=anomaly.anomaly_id)
            return await LiveDiagnosisProvider(self.settings).diagnose(anomaly, store, attribution)

        # Re-key to THIS run's anomaly. The recording was made against the same
        # deterministic detector, so the ids match in practice -- but a run at a
        # different config would otherwise emit a Diagnosis pointing at an
        # anomaly_id the console never saw, and the two panels would silently
        # fail to link.
        return self._recorded.model_copy(
            update={
                "anomaly_id": anomaly.anomaly_id,
                "diagnosis_id": f"diag-{anomaly.anomaly_id}",
                "created_ts": anomaly.detected_ts,
            }
        )


def build_provider(
    mode: str = "auto",
    settings: Settings | None = None,
    recording: Path | None = None,
) -> DiagnosisProvider:
    """Pick a provider.

    "auto" prefers the recording when it exists and there is no API key --
    i.e. it does the right thing on a laptop with no credentials -- but never
    silently prefers a recording over a working live path. Explicit beats clever
    for the one that runs on stage, so `make demo` passes "recorded" outright.
    """
    s = settings or get_settings()
    if mode == "recorded":
        return RecordedDiagnosisProvider(recording, s)
    if mode == "live":
        return LiveDiagnosisProvider(s)
    if mode != "auto":
        raise ValueError(f"unknown diagnosis mode {mode!r}; expected live|recorded|auto")

    if not s.use_llm:
        recorded = RecordedDiagnosisProvider(recording, s)
        if recorded.available:
            return recorded
    return LiveDiagnosisProvider(s)
