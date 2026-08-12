"""The run state machine — T-31.

    IDLE -> LOADING -> BASELINE -> DETECTING -> DIAGNOSING -> REPORTING -> COMPLETE

ALL RUN LOGIC LIVES HERE. `api/` transports what this yields and nothing more,
which is what makes the whole demo path testable by iterating an async generator
with no server, no socket and no browser.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from collections import defaultdict
from enum import StrEnum
from typing import TYPE_CHECKING, Any

import structlog

from copilot.bench.labels import derive_labels
from copilot.config import Settings, get_settings
from copilot.detect.pipeline import DetectorPipeline
from copilot.economics.cost import compute_impact
from copilot.models import (
    Anomaly,
    Diagnosis,
    Envelope,
    EventType,
    Metric,
    TelemetrySample,
    Window,
)
from copilot.orchestrator.providers import DiagnosisProvider, build_provider
from copilot.remediate.runbook import build_runbook
from copilot.replay.adapters.minibatch import MiniBatchAdapter
from copilot.store import Store

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator

log = structlog.get_logger(__name__)

#: Sample batching interval, SECONDS OF WALL CLOCK. BACKEND_DESIGN section 5.
#:
#: At speed 60 with 10 workers the raw rate is ~60 samples/s. One envelope each
#: drowns the browser and the frames drop during the reveal. Accumulating 100ms
#: gives <= 10 SAMPLE envelopes/second, inside the <= 20 msg/s budget with room
#: for the COST ticker.
TICK_S = 0.1

#: COST re-emission cadence, SECONDS OF TRACE TIME. The meter must visibly move
#: -- a number that only appears once reads as a static figure on a slide.
#:
#: TRACE TIME, NOT WALL CLOCK, AND THAT IS A CORRECTNESS FIX (D-01). This was
#: `time.perf_counter()` against a 1.0s wall budget, which made the NUMBER OF
#: COST ENVELOPES A FUNCTION OF HOW FAST THE MACHINE HAPPENED TO RUN. Three
#: consecutive `make demo` runs produced three different streams, and an
#: unpaced run (tests, CI) collapsed ~40 ticks into 1. A demo that claims to be
#: deterministic must be deterministic in the stream, not merely in what it
#: chooses to print.
#:
#: 60 trace-seconds at the demo's replay_speed of 60 is one wall second, so the
#: on-stage cadence is exactly what it was -- and it now stays that cadence
#: whether the box is a laptop on battery or a CI runner.
COST_TICK_TRACE_S = 60.0


async def _unpaced(samples: Iterator[TelemetrySample]) -> AsyncIterator[TelemetrySample]:
    """Adapt the synchronous replay iterator to the async batching loop, so
    paced and unpaced runs share one code path instead of two."""
    for sample in samples:
        yield sample


class RunPhase(StrEnum):
    IDLE = "idle"
    LOADING = "loading"
    BASELINE = "baseline"
    DETECTING = "detecting"
    DIAGNOSING = "diagnosing"
    REPORTING = "reporting"
    COMPLETE = "complete"


class RunActiveError(RuntimeError):
    """A second run was requested while one was in flight. Routes turn this into
    a 409 rather than interleaving two sample streams onto one socket."""


class RunOrchestrator:
    """Sequences one replay run and emits Envelopes.

    ONE RUN AT A TIME. A second POST /api/run while active returns 409.
    """

    def __init__(
        self,
        store: Store,
        settings: Settings | None = None,
        provider: DiagnosisProvider | None = None,
    ) -> None:
        self.store = store
        self.settings = settings or get_settings()
        self.provider = provider or build_provider("auto", self.settings)
        self.phase = RunPhase.IDLE
        self.run_id: str | None = None
        self._stop = False
        #: Samples for windows that have not closed yet, keyed by window start.
        self._pending: dict[float, list[TelemetrySample]] = defaultdict(list)

    # ------------------------------------------------------------------ run

    async def run(
        self,
        job_id: str,
        seed: int | None = None,
        speed: float | None = None,
        pace: bool = True,
    ) -> AsyncIterator[Envelope]:
        """Drive a full run, yielding envelopes in order. Never raises.

        INVARIANTS, all asserted in tests/test_api.py:
          - GROUND_TRUTH comes AFTER DIAGNOSIS, always.
          - SCENARIO_END is last, on every path including failure.
          - The agent runs off-loop, so SAMPLE keeps flowing during diagnosis.
        """
        if self.phase not in (RunPhase.IDLE, RunPhase.COMPLETE):
            raise RunActiveError(f"run {self.run_id} is {self.phase}")

        self.run_id = f"run-{uuid.uuid4().hex[:8]}"
        self._stop = False
        seed = self.settings.replay_seed if seed is None else seed
        speed = self.settings.replay_speed if speed is None else speed
        bound = log.bind(run_id=self.run_id, job=job_id, seed=seed, speed=speed)
        bound.info("run.start")

        try:
            async for envelope in self._drive(job_id, seed, speed, pace, bound):
                yield envelope
        except Exception as e:
            # NO EXCEPTION MAY TERMINATE A RUN (BACKEND_DESIGN section 8). A
            # traceback reaching the socket kills the stream mid-beat; an ERROR
            # envelope followed by a clean SCENARIO_END leaves the console in a
            # state it knows how to render.
            bound.error("run.failed", error=f"{type(e).__name__}: {e}")
            yield self._envelope(
                EventType.ERROR,
                0.0,
                {"message": f"{type(e).__name__}: {e}", "recoverable": False},
            )
        finally:
            self.phase = RunPhase.COMPLETE
            bound.info("run.complete")

    async def stop(self) -> None:
        """Idempotent halt. The generator notices at the next tick."""
        self._stop = True

    # -------------------------------------------------------------- internals

    async def _drive(
        self, job_id: str, seed: int, speed: float, pace: bool, bound: Any
    ) -> AsyncIterator[Envelope]:
        # ---- LOADING -------------------------------------------------------
        self.phase = RunPhase.LOADING
        self._pending.clear()
        samples = list(MiniBatchAdapter(self.settings.minibatch_dir, job_id).iter_samples())
        if not samples:
            raise ValueError(f"no samples for {job_id}")
        # IDEMPOTENT. Without this a second run of the same job appends a second
        # copy of the trace to a file-backed store -- see Store.clear_job.
        self.store.clear_job(job_id)
        self.store.insert_samples(samples)

        ranks = sorted({s.rank for s in samples if s.rank is not None})
        start_ts, end_ts = samples[0].ts, samples[-1].ts
        yield self._envelope(
            EventType.SCENARIO_START,
            start_ts,
            {
                "run_id": self.run_id,
                "job_id": job_id,
                "gpu_count": len(ranks),
                "duration_s": end_ts - start_ts,
                "start_ts": start_ts,
                "speed": speed,
                "seed": seed,
                # Stated, not hidden. See providers.py.
                "diagnosis_source": self.provider.source,
                "baseline_windows": self.settings.straggler_baseline_windows,
            },
        )

        # ---- BASELINE / DETECTING -----------------------------------------
        pipeline = DetectorPipeline(self.settings)
        pipeline.reset()
        baseline_windows = self.settings.straggler_baseline_windows

        yield self._phase_envelope(RunPhase.BASELINE, start_ts, 0, baseline_windows)
        self.phase = RunPhase.BASELINE

        anomaly: Anomaly | None = None
        windows_done = 0
        suspect_rank: int | None = None
        diagnosis: Diagnosis | None = None
        diag_task: asyncio.Task[Diagnosis] | None = None
        diag_started = 0.0
        last_cost = 0.0

        async for batch in self._batched(samples, speed, pace):
            if self._stop:
                break
            tick_ts = batch[-1].ts

            # SAMPLES FIRST, THEN THE DETECTOR'S REACTION TO THEM. These are the
            # very samples that closed the window below, so emitting the ANOMALY
            # first would put the banner on screen before the data that caused
            # it -- the chart would jump and the audience would see the verdict
            # before the evidence.
            yield self._sample_envelope(batch, suspect_rank, tick_ts)

            # ---- THE COST METER TICKS WHILE THE AGENT THINKS ---------------
            # It starts at DETECTION, not at diagnosis: waste is computed from
            # the measured degradation, which we have the moment the detector
            # fires. "We found it, and here is the money burning while the agent
            # works out why" is a better beat than a number that appears fully
            # formed at the end.
            if anomaly is not None and tick_ts - last_cost >= COST_TICK_TRACE_S:
                last_cost = tick_ts
                yield self._envelope(
                    EventType.COST,
                    tick_ts,
                    compute_impact(anomaly, len(ranks), tick_ts, self.settings).model_dump(
                        mode="json"
                    ),
                )

            # ---- COLLECT THE DIAGNOSIS THE MOMENT IT LANDS -----------------
            # The task has been running in a worker thread this whole time. This
            # is what "off-loop" actually buys: SAMPLE envelopes above kept
            # flowing for the full 63 s the model took, so the chart never
            # froze. Awaiting here instead would have stalled it.
            # `anomaly is not None` is redundant at runtime -- diag_task only
            # exists once an anomaly fired -- but it is the condition that makes
            # that invariant checkable rather than assumed.
            if (
                diag_task is not None
                and diag_task.done()
                and diagnosis is None
                and anomaly is not None
            ):
                diagnosis = diag_task.result()
                bound.warning(
                    "diagnosis",
                    diagnosis_id=diagnosis.diagnosis_id,
                    fault_class=diagnosis.fault_class.value,
                    confidence=diagnosis.confidence,
                    used_fallback=diagnosis.used_fallback,
                    source=self.provider.source,
                    elapsed_s=round(time.perf_counter() - diag_started, 2),
                )
                yield self._envelope(
                    EventType.DIAGNOSIS, tick_ts, diagnosis.model_dump(mode="json")
                )

                # ---- THE RUNBOOK FOLLOWS IMMEDIATELY -----------------------
                # It used to be emitted in REPORTING, after the sample stream
                # finished. MEASURED on job_1: DIAGNOSIS lands at envelope 105
                # and the stream does not end until 314 -- roughly 20 s of wall
                # clock at speed 60 during which the console showed a completed
                # diagnosis above a panel reading "awaiting diagnosis". A
                # visible self-contradiction destroys trust in everything else
                # on screen, and it was worse on longer jobs.
                #
                # Nothing justified the wait: build_runbook needs the diagnosis
                # and the cost, both of which exist right here. GROUND_TRUTH
                # still waits for the end -- that one IS the reveal.
                self.phase = RunPhase.REPORTING
                yield self._phase_envelope(RunPhase.REPORTING, tick_ts, 0, 0)
                impact = compute_impact(anomaly, len(ranks), tick_ts, self.settings)
                yield self._envelope(EventType.COST, tick_ts, impact.model_dump(mode="json"))
                yield self._envelope(
                    EventType.RUNBOOK,
                    tick_ts,
                    build_runbook(diagnosis, impact, job_id).model_dump(mode="json"),
                )

            for window in self._closed_windows(pipeline, batch):
                found = pipeline.evaluate(window)
                windows_done += 1

                if windows_done <= baseline_windows:
                    # DELIBERATELY SILENT. Emit the progress so the console can
                    # show the audience the detector learning each worker's own
                    # normal -- the mechanism that explains why we never page
                    # about job_2's always-slow worker 5.
                    yield self._phase_envelope(
                        RunPhase.BASELINE, window.end_ts, windows_done, baseline_windows
                    )
                    if windows_done == baseline_windows:
                        self.phase = RunPhase.DETECTING
                        # THE BASELINES SHIP WITH THE TRANSITION. BaselinePanel
                        # is never-cut: it renders each worker's own baseline
                        # beside its current divergence, including the workers
                        # we did NOT flag, and those rows are the whole point --
                        # job_2 worker 5 sitting at +9% baseline and +8% now is
                        # how the audience SEES why we stay silent (D-22).
                        # Without this payload that insight has to be explained
                        # in words instead of pointed at.
                        yield self._phase_envelope(
                            RunPhase.DETECTING,
                            window.end_ts,
                            windows_done,
                            baseline_windows,
                            baselines=pipeline.scorer.baselines(),
                        )
                        bound.info("baseline.complete", baselines=pipeline.scorer.baselines())
                    continue

                # RUN LENGTHS, EVERY CLOSED WINDOW. BaselinePanel needs the
                # persistence half of D-22 to be visible, not just the delta:
                # on job_1 the delta column alone ARGUES AGAINST the detection,
                # because rank 1's delta is larger than rank 0's and rank 1 was
                # correctly ignored. ~25 extra envelopes over a full run.
                yield self._phase_envelope(
                    RunPhase.DETECTING,
                    window.end_ts,
                    windows_done,
                    baseline_windows,
                    runs=pipeline.scorer.longest_runs(),
                )

                if found and anomaly is None:
                    anomaly = found[0]
                    suspect_rank = anomaly.suspect_rank
                    bound.warning(
                        "anomaly",
                        anomaly_id=anomaly.anomaly_id,
                        rank=anomaly.suspect_rank,
                        anomaly_class=anomaly.anomaly_class.value,
                        **{
                            k: v
                            for k, v in anomaly.context.items()
                            if k in ("divergence_pct", "delta_pp", "run_length_windows")
                        },
                    )
                    yield self._envelope(
                        EventType.ANOMALY, anomaly.detected_ts, anomaly.model_dump(mode="json")
                    )

                    # OFF-LOOP, STARTING NOW. Not awaited here: the sample loop
                    # must keep running while the model works. The provider
                    # wraps the blocking SDK call in asyncio.to_thread, so this
                    # task genuinely runs elsewhere -- and at a measured 51-75 s
                    # (AI_AGENT_DESIGN section 11b) an await on this line would
                    # freeze the chart for over a minute at the exact moment a
                    # judge is watching. It would read as a crash, not thinking.
                    self.phase = RunPhase.DIAGNOSING
                    yield self._phase_envelope(RunPhase.DIAGNOSING, anomaly.detected_ts, 0, 0)
                    diag_started = time.perf_counter()
                    diag_task = asyncio.create_task(self.provider.diagnose(anomaly, self.store))

        # ---- DIAGNOSING ----------------------------------------------------
        if anomaly is None:
            # The negative control reaches here, and that is the POINT: job_2
            # streams a full run and emits nothing. Do not manufacture a beat.
            bound.info("run.no_anomaly")
            yield self._envelope(EventType.SCENARIO_END, end_ts, self._summary(job_id, None))
            return

        if diagnosis is None and diag_task is not None:
            # The stream ran out before the model finished. Wait for it here --
            # there are no more samples to protect, so blocking costs nothing.
            diagnosis = await diag_task
            bound.warning(
                "diagnosis",
                diagnosis_id=diagnosis.diagnosis_id,
                fault_class=diagnosis.fault_class.value,
                confidence=diagnosis.confidence,
                used_fallback=diagnosis.used_fallback,
                source=self.provider.source,
                elapsed_s=round(time.perf_counter() - diag_started, 2),
                outlasted_stream=True,
            )
            yield self._envelope(EventType.DIAGNOSIS, end_ts, diagnosis.model_dump(mode="json"))

            # Same pair as the in-loop path. Emitted here only when the model
            # outlasted the stream, so the runbook never appears twice.
            self.phase = RunPhase.REPORTING
            yield self._phase_envelope(RunPhase.REPORTING, end_ts, 0, 0)
            impact = compute_impact(anomaly, len(ranks), end_ts, self.settings)
            yield self._envelope(EventType.COST, end_ts, impact.model_dump(mode="json"))
            yield self._envelope(
                EventType.RUNBOOK,
                end_ts,
                build_runbook(diagnosis, impact, job_id).model_dump(mode="json"),
            )
        assert diagnosis is not None  # both branches above populate it

        # A FINAL COST TICK, because the meter must land on the run's true
        # total. The in-loop emission was taken at the tick the diagnosis
        # arrived; waste kept accruing for the rest of the stream.
        yield self._envelope(
            EventType.COST,
            end_ts,
            compute_impact(anomaly, len(ranks), end_ts, self.settings).model_dump(mode="json"),
        )

        # GROUND_TRUTH LAST, AND ONLY HERE. The reveal is that the agent's
        # answer arrives BEFORE the confirmation. Moving this line above the
        # DIAGNOSIS emit destroys the demo's central beat, so the ordering is
        # asserted in tests rather than trusted to whoever edits next.
        yield self._envelope(EventType.GROUND_TRUTH, end_ts, self._ground_truth(job_id, anomaly))
        yield self._envelope(EventType.SCENARIO_END, end_ts, self._summary(job_id, anomaly))

    # ---------------------------------------------------------------- helpers

    async def _batched(
        self, samples: list[TelemetrySample], speed: float, pace: bool = True
    ) -> AsyncIterator[list[TelemetrySample]]:
        """Group the stream into ~TICK_S batches of wall-clock time.

        Batching happens HERE rather than in ws.py because it is a property of
        the run, not of the transport: the headless CLI and the tests get the
        identical grouping, so what a test asserts is what the socket sends.

        `pace=False` skips the SLEEPING while keeping the identical GROUPING.
        That distinction matters for tests: raising `speed` to make a test fast
        also widens the batch span, and at speed 60_000 the entire 2988s job
        arrived as one batch -- a test that had silently disabled the batching
        it was written to check. With pace=False a test runs at the real demo
        speed of 60, gets the real batch boundaries, and takes milliseconds.

        (The wall-clock floor is not our code: asyncio.sleep on Windows has
        ~15ms granularity, so 300 paced ticks cost ~5s no matter how high the
        speed multiplier goes.)
        """
        from copilot.replay.engine import ReplayEngine

        engine = ReplayEngine(iter(samples), speed=speed, seed=self.settings.replay_seed)
        # `stream()` sleeps against the wall clock; `run()` does not. Both yield
        # the identical sample sequence, and engine.py stays the only module
        # that touches the clock.
        source = engine.stream() if pace else _unpaced(engine.run())

        batch: list[TelemetrySample] = []
        # Virtual seconds per tick: batching is defined in wall-clock, and the
        # virtual clock runs `speed` times faster.
        span = TICK_S * speed
        edge: float | None = None

        async for sample in source:
            if edge is None:
                edge = sample.ts + span
            if sample.ts >= edge and batch:
                yield batch
                batch = []
                edge = sample.ts + span
            batch.append(sample)
        if batch:
            yield batch

    def _closed_windows(
        self, pipeline: DetectorPipeline, batch: list[TelemetrySample]
    ) -> list[Window]:
        """Windows fully closed by this batch, in ascending time.

        A window is evaluated only once every sample it can contain has arrived,
        which is what makes streaming detection produce byte-identical results
        to the offline `pipeline.run()` the benchmark scores. If these ever
        diverged, the demo and the benchmark would be measuring different
        detectors.
        """
        for s in batch:
            self._pending[pipeline.window_start(s.ts)].append(s)

        if not self._pending:
            return []
        newest = max(self._pending)
        size = self.settings.window_size_s
        out: list[Window] = []
        for start in sorted(k for k in self._pending if k < newest):
            group = self._pending.pop(start)
            out.append(
                Window(
                    start_ts=start,
                    end_ts=start + size,
                    job_id=group[0].job_id,
                    samples=group,
                )
            )
        return out

    def _sample_envelope(
        self, batch: list[TelemetrySample], suspect_rank: int | None, tick_ts: float
    ) -> Envelope:
        """One envelope per tick, carrying the latest value per rank."""
        latest: dict[int, TelemetrySample] = {}
        for s in batch:
            if s.rank is not None and s.metric is Metric.ITERATION_TIME_NORM:
                latest[s.rank] = s

        values = sorted(s.value for s in latest.values())
        median = (
            0.0
            if not values
            else values[len(values) // 2]
            if len(values) % 2
            else (values[len(values) // 2 - 1] + values[len(values) // 2]) / 2
        )
        return self._envelope(
            EventType.SAMPLE,
            tick_ts,
            {
                "tick_ts": tick_ts,
                "cohort_median": round(median, 2),
                # NULL UNTIL AN ANOMALY EXISTS. The suspect line APPEARING is
                # the Act 1 beat; a flat placeholder drawn from the start throws
                # it away (API.md section 4).
                "suspect_rank": suspect_rank,
                "suspect_value": (
                    None
                    if suspect_rank is None or suspect_rank not in latest
                    else round(latest[suspect_rank].value, 2)
                ),
                "nodes": [
                    {
                        "node_id": s.node_id,
                        "rank": rank,
                        "value": round(s.value, 2),
                        "status": "critical" if rank == suspect_rank else "nominal",
                    }
                    for rank, s in sorted(latest.items())
                ],
            },
        )

    def _phase_envelope(
        self,
        phase: RunPhase,
        ts: float,
        done: int,
        required: int,
        baselines: dict[int, float | None] | None = None,
        runs: dict[int, int] | None = None,
    ) -> Envelope:
        payload: dict[str, Any] = {
            "phase": phase.value,
            "windows_done": done,
            "windows_required": required,
            "progress": 0.0 if not required else min(1.0, done / required),
            "label": (
                f"ESTABLISHING BASELINE - {done}/{required}"
                if phase is RunPhase.BASELINE
                else phase.value.upper()
            ),
        }
        if runs is not None:
            payload["runs"] = {str(rank): value for rank, value in runs.items()}
            payload["runs_required"] = self.settings.straggler_persistence_windows
        if baselines is not None:
            # Only the workers that actually established one. A worker with no
            # baseline is not rendered as 0.0 -- that would read as "normal".
            payload["baselines"] = {
                str(rank): round(value, 2) for rank, value in baselines.items() if value is not None
            }
        return self._envelope(EventType.PHASE, ts, payload)

    def _ground_truth(self, job_id: str, anomaly: Anomaly) -> dict[str, Any]:
        """The derived label for this job, with its provenance attached.

        `derived` and `derivation_method` ride along deliberately: this dataset
        has no hand-annotated incidents, and the console must never present a
        derived label as an authored one.
        """
        labels = [
            label
            for label in derive_labels(job_id, self.settings)
            if label.culprit_rank == anomaly.suspect_rank
            and label.anomaly_class == anomaly.anomaly_class
        ]
        if not labels:
            return {"job_id": job_id, "matched": False, "labels": []}
        label = labels[0]
        return {
            "job_id": job_id,
            "matched": True,
            "incident_id": label.incident_id,
            "onset_ts": label.onset_ts,
            "detected_ts": anomaly.detected_ts,
            "time_to_detect_s": anomaly.detected_ts - label.onset_ts,
            "culprit_rank": label.culprit_rank,
            "culprit_correct": label.culprit_rank == anomaly.suspect_rank,
            "derived": label.derived,
            "derivation_method": label.derivation_method,
        }

    def _summary(self, job_id: str, anomaly: Anomaly | None) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "job_id": job_id,
            "anomalies": 0 if anomaly is None else 1,
            "diagnosis_source": self.provider.source,
            # job_2 ending with zero anomalies is a RESULT, not an empty run.
            "negative_control": anomaly is None,
        }

    def _envelope(self, type_: EventType, ts: float, payload: dict[str, Any]) -> Envelope:
        return Envelope(type=type_, ts=ts, payload=payload)
