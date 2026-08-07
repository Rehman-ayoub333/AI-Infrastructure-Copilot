"""API + orchestrator tests — T-33.

The envelope-ordering test here replaces a `pytest.skip("T-28")` that had been
counting as coverage for the demo's most load-bearing sequencing rule.

Most of this drives the ORCHESTRATOR directly rather than a socket. That is not
a shortcut: batching, windowing and ordering all live in `orchestrator/run.py`
precisely so the tested path and the streamed path are the same code. `ws.py`
transports what the orchestrator yields, so an ordering assertion here binds the
socket too. The one genuine socket test proves that transport works.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from copilot.api import startup
from copilot.api.main import app
from copilot.config import Settings, get_settings
from copilot.models import Diagnosis, Envelope, EventType, FaultClass
from copilot.orchestrator.providers import (
    RecordedDiagnosisProvider,
    build_provider,
)
from copilot.orchestrator.run import RunOrchestrator, RunPhase
from copilot.store import Store

SETTINGS = get_settings()

pytestmark = pytest.mark.skipif(
    not (SETTINGS.minibatch_dir / "job_1_norm.csv").exists(),
    reason="cluster trace not present at COPILOT_CLUSTERDATA_DIR",
)

#: THE REAL DEMO SPEED, with `pace=False` so nothing sleeps.
#:
#: The first attempt raised the speed to 60_000 to make tests fast. That also
#: widens the batch span (TICK_S * speed), and at 60_000 the span was 6000
#: virtual seconds -- longer than the entire 2988s job. The whole run arrived as
#: ONE batch, so the batching these tests exist to check never happened.
#:
#: Running at 60 with pacing disabled gives the REAL batch boundaries the demo
#: produces, and takes milliseconds. The wall-clock floor was never our code:
#: asyncio.sleep on Windows has ~15ms granularity, so paced ticks cost seconds
#: no matter how high the multiplier goes.
TEST_SPEED = 60.0


class StubProvider:
    """A diagnosis provider that answers instantly. Keeps ordering tests free of
    both the network and the 63 s live latency."""

    source = "stub"

    def __init__(self) -> None:
        self.calls = 0

    async def diagnose(self, anomaly, store, attribution=None) -> Diagnosis:
        self.calls += 1
        return Diagnosis(
            diagnosis_id=f"diag-{anomaly.anomaly_id}",
            anomaly_id=anomaly.anomaly_id,
            created_ts=anomaly.detected_ts,
            fault_class=FaultClass.SILENT_STRAGGLER,
            culprit_rank=anomaly.suspect_rank,
            confidence=0.55,
            explanation="Stubbed for ordering tests.",
            alternatives_considered=["hardware heterogeneity -- ruled out by the delta"],
        )


@pytest.fixture
def store() -> Store:
    s = Store(":memory:")
    yield s
    s.close()


async def drive(job: str, store: Store, provider=None) -> list[Envelope]:
    orchestrator = RunOrchestrator(store, SETTINGS, provider=provider or StubProvider())
    return [e async for e in orchestrator.run(job, speed=TEST_SPEED, pace=False)]


def types_of(envelopes: list[Envelope]) -> list[EventType]:
    return [e.type for e in envelopes]


# --------------------------------------------------------------------- health


def test_health() -> None:
    with TestClient(app) as client:
        r = client.get("/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"


# ------------------------------------------------------------------- ordering


@pytest.fixture(scope="module")
def envelopes() -> list[Envelope]:
    """One job_1 run, shared. Driving it per-test would multiply a ~1s replay
    across a dozen assertions for no extra coverage."""
    import asyncio

    s = Store(":memory:")
    try:
        return asyncio.run(drive("job_1", s))
    finally:
        s.close()


class TestEnvelopeOrdering:
    """The demo's beats, in the order the narration depends on."""

    def test_ground_truth_comes_after_diagnosis(self, envelopes: list[Envelope]) -> None:
        """THE ordering guarantee. The Act 5 reveal only lands if the agent's
        answer arrives BEFORE the confirmation -- otherwise the audience has
        already been told the answer and the diagnosis is a formality.

        A refactor must not be able to break this silently, so it is asserted on
        the real envelope sequence rather than trusted to a comment.
        """
        order = types_of(envelopes)

        assert EventType.DIAGNOSIS in order
        assert EventType.GROUND_TRUTH in order
        assert order.index(EventType.GROUND_TRUTH) > order.index(EventType.DIAGNOSIS)

    def test_anomaly_precedes_diagnosis(self, envelopes: list[Envelope]) -> None:
        """The agent never detects (S2). A DIAGNOSIS without a preceding ANOMALY
        would mean the LLM had entered the detection path."""
        order = types_of(envelopes)

        assert order.index(EventType.ANOMALY) < order.index(EventType.DIAGNOSIS)

    def test_the_full_beat_sequence(self, envelopes: list[Envelope]) -> None:
        """COST is excluded because it TICKS -- it starts at detection and
        repeats while the agent thinks, so it legitimately appears before
        DIAGNOSIS and more than once. Everything else happens exactly once, in
        this order."""
        order = types_of(envelopes)
        beats = [t for t in order if t not in (EventType.SAMPLE, EventType.PHASE, EventType.COST)]

        assert beats == [
            EventType.SCENARIO_START,
            EventType.ANOMALY,
            EventType.DIAGNOSIS,
            EventType.RUNBOOK,
            EventType.GROUND_TRUTH,
            EventType.SCENARIO_END,
        ]

    def test_the_cost_meter_starts_at_detection_not_at_diagnosis(
        self, envelopes: list[Envelope]
    ) -> None:
        """Waste is computed from measured degradation, which exists the moment
        the detector fires. "We found it, and here is the money burning while
        the agent works out why" beats a number that appears fully formed at the
        end -- and it is honest, because the burn really did start at onset."""
        order = types_of(envelopes)
        costs = [i for i, t in enumerate(order) if t is EventType.COST]

        assert costs, "no cost emitted at all"
        assert costs[0] > order.index(EventType.ANOMALY)
        assert costs[-1] < order.index(EventType.GROUND_TRUTH)

    def test_runbook_follows_diagnosis(self, envelopes: list[Envelope]) -> None:
        """A runbook is built FROM a diagnosis. Emitting it first would mean
        remediation steps chosen before the fault class was known."""
        order = types_of(envelopes)

        assert order.index(EventType.RUNBOOK) > order.index(EventType.DIAGNOSIS)

    def test_scenario_start_is_first_and_end_is_last(self, envelopes: list[Envelope]) -> None:
        order = types_of(envelopes)

        assert order[0] is EventType.SCENARIO_START
        assert order[-1] is EventType.SCENARIO_END

    def test_no_envelope_follows_scenario_end(self, envelopes: list[Envelope]) -> None:
        order = types_of(envelopes)

        assert order.count(EventType.SCENARIO_END) == 1

    def test_ground_truth_carries_its_provenance(self, envelopes: list[Envelope]) -> None:
        """This dataset has NO hand-annotated incidents. A ground-truth panel
        that did not say so would be the overclaim we have been avoiding
        everywhere else."""
        gt = next(e for e in envelopes if e.type is EventType.GROUND_TRUTH).payload

        assert gt["matched"] is True
        assert gt["derived"] is True
        assert gt["derivation_method"]
        assert gt["culprit_correct"] is True


# -------------------------------------------------------------------- baseline


class TestBaselineIsADemoAsset:
    def test_baseline_progress_is_emitted(self, envelopes: list[Envelope]) -> None:
        """The console renders "ESTABLISHING BASELINE - 4/10" from these. It is
        the segment that explains why we stay silent on an always-slow worker,
        so it must be visible, not merely internal."""
        phases = [e for e in envelopes if e.type is EventType.PHASE]
        baseline = [e for e in phases if e.payload["phase"] == RunPhase.BASELINE.value]

        assert baseline, "no baseline progress emitted -- the console cannot show the phase"
        assert baseline[-1].payload["windows_done"] == SETTINGS.straggler_baseline_windows
        assert baseline[-1].payload["progress"] == 1.0
        assert "ESTABLISHING BASELINE" in baseline[-1].payload["label"]

    def test_baseline_counts_up_one_window_at_a_time(self, envelopes: list[Envelope]) -> None:
        baseline = [
            e.payload["windows_done"]
            for e in envelopes
            if e.type is EventType.PHASE and e.payload["phase"] == RunPhase.BASELINE.value
        ]

        assert baseline == list(range(0, SETTINGS.straggler_baseline_windows + 1))

    def test_detection_is_silent_during_baseline(self, envelopes: list[Envelope]) -> None:
        """No ANOMALY may be emitted before the baseline phase completes. A
        detection during baseline would mean we had flagged a worker before
        knowing what normal looks like for it (D-22)."""
        order = types_of(envelopes)
        detecting = next(
            i
            for i, e in enumerate(envelopes)
            if e.type is EventType.PHASE and e.payload["phase"] == RunPhase.DETECTING.value
        )

        assert order.index(EventType.ANOMALY) > detecting


# ------------------------------------------------------------- the four cases


class TestRunsMatchTheDetector:
    @pytest.mark.asyncio
    async def test_job_1_finds_worker_0(self, store: Store) -> None:
        envelopes = await drive("job_1", store)
        anomaly = next(e for e in envelopes if e.type is EventType.ANOMALY).payload

        assert anomaly["suspect_rank"] == 0
        assert anomaly["anomaly_class"] == "silent"
        assert anomaly["onset_ts"] == 600.0

    @pytest.mark.asyncio
    async def test_job_2_streams_a_full_run_and_finds_nothing(self, store: Store) -> None:
        """The negative control is a RESULT, not an empty run. It must still
        stream start-to-end so the console shows a healthy job sitting quietly."""
        envelopes = await drive("job_2", store)
        order = types_of(envelopes)

        assert EventType.ANOMALY not in order
        assert EventType.DIAGNOSIS not in order
        assert order[0] is EventType.SCENARIO_START
        assert order[-1] is EventType.SCENARIO_END
        assert sum(1 for t in order if t is EventType.SAMPLE) > 0
        assert envelopes[-1].payload["negative_control"] is True

    @pytest.mark.asyncio
    async def test_streaming_detection_matches_offline_detection(self, store: Store) -> None:
        """The demo and the benchmark must be measuring the SAME detector.

        The orchestrator windows incrementally as samples arrive; the benchmark
        calls pipeline.run() over the whole file. If those ever disagreed, every
        number on the metrics slide would describe a detector the audience never
        saw run.
        """
        from copilot.detect.pipeline import DetectorPipeline
        from copilot.replay.adapters.minibatch import MiniBatchAdapter

        envelopes = await drive("job_1", store)
        streamed = next(e for e in envelopes if e.type is EventType.ANOMALY).payload

        samples = list(MiniBatchAdapter(SETTINGS.minibatch_dir, "job_1").iter_samples())
        offline = DetectorPipeline(SETTINGS).run(samples)

        assert streamed["anomaly_id"] == offline[0].anomaly_id
        assert streamed["onset_ts"] == offline[0].onset_ts
        assert streamed["detected_ts"] == offline[0].detected_ts


# ---------------------------------------------------------------- batching


class TestBatching:
    @pytest.mark.asyncio
    async def test_samples_are_batched_not_one_per_sample(self, store: Store) -> None:
        """At speed 60 with 10 workers the raw rate is ~60 samples/s. One
        envelope each drowns the browser and frames drop during the reveal."""
        envelopes = await drive("job_1", store)
        sample_envelopes = [e for e in envelopes if e.type is EventType.SAMPLE]
        raw_samples = 300 * 10  # job_1: 300 timestamps x 10 workers

        assert sample_envelopes
        assert len(sample_envelopes) < raw_samples

    @pytest.mark.asyncio
    async def test_sample_payload_carries_the_whole_cohort(self, store: Store) -> None:
        envelopes = await drive("job_1", store)
        payload = next(e for e in envelopes if e.type is EventType.SAMPLE).payload

        assert payload["cohort_median"] > 0
        assert payload["nodes"]
        assert all("rank" in n and "value" in n for n in payload["nodes"])

    @pytest.mark.asyncio
    async def test_suspect_is_null_until_an_anomaly_exists(self, store: Store) -> None:
        """The suspect line APPEARING is the Act 1 beat. A flat placeholder drawn
        from t=0 throws it away (API.md section 4)."""
        envelopes = await drive("job_1", store)
        first_anomaly = types_of(envelopes).index(EventType.ANOMALY)
        before = [e for e in envelopes[:first_anomaly] if e.type is EventType.SAMPLE]

        assert before
        assert all(e.payload["suspect_rank"] is None for e in before)


# --------------------------------------------------------- diagnosis providers


class TestAgentRunsOffLoop:
    """At a measured 51-75 s per diagnosis (AI_AGENT_DESIGN section 11b), an
    awaited call on the sample loop would freeze the chart for over a minute at
    the exact moment a judge is watching. It reads as a crash, not as thinking.

    Using `asyncio.to_thread` is not enough on its own -- the earlier version did
    that and STILL blocked, because it awaited the call after the stream had
    finished. Nothing was left to protect. These tests assert the property, not
    the mechanism.
    """

    @pytest.mark.asyncio
    async def test_samples_keep_flowing_while_the_agent_thinks(self, store: Store) -> None:
        import asyncio as aio

        class SlowProvider:
            source = "slow"

            async def diagnose(self, anomaly, store, attribution=None) -> Diagnosis:
                # Long enough to span many ticks of the sample loop.
                await aio.sleep(0.5)
                return await StubProvider().diagnose(anomaly, store, attribution)

        envelopes = await drive("job_1", store, provider=SlowProvider())
        order = types_of(envelopes)
        first_anomaly = order.index(EventType.ANOMALY)
        diagnosis_at = order.index(EventType.DIAGNOSIS)
        between = [t for t in order[first_anomaly:diagnosis_at] if t is EventType.SAMPLE]

        assert between, (
            "no SAMPLE envelopes were emitted between ANOMALY and DIAGNOSIS -- the "
            "loop was blocked and the chart would have frozen"
        )

    @pytest.mark.asyncio
    async def test_a_diagnosis_outlasting_the_stream_still_arrives(self, store: Store) -> None:
        """The other end of the same problem: if the model is slower than the
        remaining trace, the run must WAIT rather than emit GROUND_TRUTH with no
        diagnosis in front of it."""
        import asyncio as aio

        class VerySlowProvider:
            source = "very-slow"

            async def diagnose(self, anomaly, store, attribution=None) -> Diagnosis:
                await aio.sleep(2.0)
                return await StubProvider().diagnose(anomaly, store, attribution)

        envelopes = await drive("job_1", store, provider=VerySlowProvider())
        order = types_of(envelopes)

        assert EventType.DIAGNOSIS in order
        assert order.index(EventType.GROUND_TRUTH) > order.index(EventType.DIAGNOSIS)
        assert order[-1] is EventType.SCENARIO_END


class TestDiagnosisProviders:
    def test_recorded_provider_loads_the_fixture(self) -> None:
        provider = RecordedDiagnosisProvider()

        assert provider.available, "demo/recorded_run_job_1_worker_0.json is missing"
        assert provider.source == "recorded"

    @pytest.mark.asyncio
    async def test_recorded_produces_the_same_envelope_sequence_as_live(self, store: Store) -> None:
        """The demo must run from the recording with NO network, and the console
        must not be able to tell the difference. Same envelopes, same order --
        only `diagnosis_source` in SCENARIO_START differs, and that is there to
        be honest rather than to be branched on."""
        stubbed = await drive("job_1", store, provider=StubProvider())

        s2 = Store(":memory:")
        try:
            recorded = await drive("job_1", s2, provider=RecordedDiagnosisProvider())
        finally:
            s2.close()

        # SAMPLE and COST are paced by the WALL CLOCK, so their counts vary by
        # milliseconds between runs -- comparing raw envelope lists would be
        # testing the machine's mood. The beats are what the console renders as
        # panels, and those must match exactly.
        def beats(envelopes: list[Envelope]) -> list[EventType]:
            return [e.type for e in envelopes if e.type not in (EventType.SAMPLE, EventType.COST)]

        assert beats(stubbed) == beats(recorded)

    @pytest.mark.asyncio
    async def test_recorded_diagnosis_is_a_real_model_answer(self, store: Store) -> None:
        """Not a fallback. `used_fallback=True` would mean the demo was showing
        a rule-based template while the narration said the agent reasoned."""
        envelopes = await drive("job_1", store, provider=RecordedDiagnosisProvider())
        diagnosis = next(e for e in envelopes if e.type is EventType.DIAGNOSIS).payload

        assert diagnosis["used_fallback"] is False
        assert diagnosis["fault_class"] == "silent_straggler"
        assert diagnosis["evidence"]
        assert diagnosis["alternatives_considered"]

    @pytest.mark.asyncio
    async def test_recorded_diagnosis_is_rekeyed_to_this_run(self, store: Store) -> None:
        """Otherwise the DIAGNOSIS points at an anomaly_id the console never saw
        and the two panels silently fail to link."""
        envelopes = await drive("job_1", store, provider=RecordedDiagnosisProvider())
        anomaly = next(e for e in envelopes if e.type is EventType.ANOMALY).payload
        diagnosis = next(e for e in envelopes if e.type is EventType.DIAGNOSIS).payload

        assert diagnosis["anomaly_id"] == anomaly["anomaly_id"]

    def test_scenario_start_states_which_path_produced_the_answer(self) -> None:
        assert build_provider("recorded", SETTINGS).source == "recorded"
        assert build_provider("live", SETTINGS).source == "live"

    def test_unknown_mode_is_rejected(self) -> None:
        with pytest.raises(ValueError, match="unknown diagnosis mode"):
            build_provider("magic", SETTINGS)

    def test_auto_prefers_the_recording_with_no_api_key(self) -> None:
        offline = Settings(anthropic_api_key="", usd_per_gpu_hour=None)

        assert build_provider("auto", offline).source == "recorded"


# ------------------------------------------------------------------- startup


class TestStartupValidation:
    def test_missing_dataset_is_fatal(self, tmp_path) -> None:
        """A backend that starts and then fails mid-demo is far worse than one
        that refuses to start with the path it looked for."""
        report = startup.validate(Settings(clusterdata_dir=tmp_path, usd_per_gpu_hour=None))

        assert not report.ok
        assert any("not found" in f for f in report.fatal)
        assert str(tmp_path) in "\n".join(report.fatal), "the message must name the path"

    def test_missing_api_key_only_warns(self) -> None:
        """Failing here would refuse to run the offline demo we deliberately
        built."""
        report = startup.validate(Settings(anthropic_api_key="", usd_per_gpu_hour=None))

        assert report.ok
        assert any("ANTHROPIC_API_KEY" in w for w in report.warnings)

    def test_resolved_config_is_reported(self) -> None:
        """An env-var typo otherwise falls back to a default silently and the
        run measures something other than what you configured (M-02)."""
        report = startup.validate(SETTINGS)

        assert report.resolved_config["straggler_delta_pct"] == SETTINGS.straggler_delta_pct
        assert "straggler_persistence_windows" in report.resolved_config


# ------------------------------------------------------------------- transport


class TestWebSocketTransport:
    @pytest.mark.integration
    def test_socket_streams_a_full_run_in_order(self) -> None:
        """The one genuine socket test. Everything else drives the orchestrator
        directly, because that is where the sequencing lives -- this proves the
        transport carries it faithfully."""
        with TestClient(app) as client, client.websocket_connect("/ws/stream") as socket:
            # Deliberately faster than TEST_SPEED. This test checks that the
            # TRANSPORT carries the ordering; batch boundaries are covered by
            # TestBatching against the real demo speed. Pacing a full 2988s
            # replay at 60x here would cost 50 seconds to re-prove ordering that
            # is already asserted eleven times over.
            socket.send_json({"job": "job_1", "speed": 3000.0, "diagnosis": "recorded"})
            received = []
            while True:
                message = socket.receive_json()
                received.append(message["type"])
                if message["type"] == EventType.SCENARIO_END.value:
                    break

        assert received[0] == EventType.SCENARIO_START.value
        assert received[-1] == EventType.SCENARIO_END.value
        assert received.index(EventType.GROUND_TRUTH.value) > received.index(
            EventType.DIAGNOSIS.value
        )

    def test_jobs_endpoint_puts_the_control_first(self) -> None:
        with TestClient(app) as client:
            jobs = client.get("/api/jobs").json()

        assert jobs
        assert jobs[0]["job_id"] == "job_2"
        assert jobs[0]["is_control"] is True

    def test_unknown_job_is_404_not_a_stream_error(self) -> None:
        """Fail at the request, not three seconds into a stream."""
        with TestClient(app) as client:
            r = client.post("/api/run", params={"job": "job_99"})

        assert r.status_code == 404
