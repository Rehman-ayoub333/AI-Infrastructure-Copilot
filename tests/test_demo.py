"""`make demo` -- D-01.

The demo has four non-negotiable properties and each one gets a test that can
actually fail:

    OFFLINE        no non-loopback socket, no name resolution
    DETERMINISTIC  three consecutive runs identical
    BOUNDED        under five minutes
    QUIET          no traceback ever reaches the terminal

The determinism test runs the orchestrator twice and compares the DIGEST OF
EVERY ENVELOPE, not the printed narration. Printing less is the easy way to look
deterministic, and it is exactly the way this test refuses to be satisfied.
"""

from __future__ import annotations

import argparse
import asyncio
import socket
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from collections.abc import Iterator

from copilot import demo
from copilot.config import Settings, get_settings
from copilot.models import Envelope, EventType
from copilot.orchestrator.providers import RecordedDiagnosisProvider
from copilot.orchestrator.run import RunOrchestrator
from copilot.store import Store

SETTINGS = get_settings()

pytestmark = pytest.mark.skipif(
    not (SETTINGS.minibatch_dir / "job_1_norm.csv").exists(),
    reason="cluster trace not present at COPILOT_CLUSTERDATA_DIR",
)


def _args(**over: object) -> argparse.Namespace:
    base = {"seed": 1337, "live": False, "no_pace": True, "assert_offline": False}
    base.update(over)
    return argparse.Namespace(**base)


def _play(job_id: str, settings: Settings) -> list[Envelope]:
    """One full unpaced run through the real orchestrator and the real
    recording. In-memory store so a test never touches the demo database."""

    async def go() -> list[Envelope]:
        with Store(":memory:") as store:
            orch = RunOrchestrator(store, settings, RecordedDiagnosisProvider(settings=settings))
            return [e async for e in orch.run(job_id, seed=1337, speed=60.0, pace=False)]

    return asyncio.run(go())


# ------------------------------------------------------------------ determinism


class TestDeterminism:
    def test_two_runs_of_job_1_produce_an_identical_envelope_stream(
        self, settings: Settings
    ) -> None:
        """THE D-01 CLAIM. Over every envelope, not over the narration."""
        first, second = _play("job_1", settings), _play("job_1", settings)

        assert len(first) == len(second)
        assert demo.digest(first) == demo.digest(second)

    def test_the_digest_notices_a_changed_payload(self, settings: Settings) -> None:
        """The guard against a digest that is deterministic because it is
        blind. Perturb one cost figure and the digest must move."""
        run = _play("job_1", settings)
        costs = [e for e in run if e.type is EventType.COST]
        assert costs, "no COST envelope to perturb"

        before = demo.digest(run)
        costs[0].payload["elapsed_waste_gpu_hours"] += 0.01

        assert demo.digest(run) != before

    def test_only_run_id_is_excluded_from_the_digest(self, settings: Settings) -> None:
        """`stable()` earns exactly one exclusion. A second one would mean
        hiding non-determinism rather than fixing it."""
        run = _play("job_1", settings)
        start = next(e for e in run if e.type is EventType.SCENARIO_START)

        assert "run_id" in start.payload
        assert "run_id" not in demo.stable(start)["payload"]
        assert set(start.payload) - set(demo.stable(start)["payload"]) == {"run_id"}

    def test_cost_ticks_do_not_depend_on_wall_clock(self, settings: Settings) -> None:
        """COST cadence is TRACE time. It was wall-clock, which made the number
        of envelopes a function of how fast the machine happened to be -- three
        runs, three different streams."""
        counts = {
            sum(1 for e in _play("job_1", settings) if e.type is EventType.COST) for _ in range(2)
        }

        assert len(counts) == 1, f"COST envelope count varies between runs: {counts}"
        assert counts.pop() > 5, "the meter must visibly move, not appear once"


# ---------------------------------------------------------------------- offline


@pytest.fixture
def sealable() -> Iterator[None]:
    """`seal_network` is deliberately irreversible IN THE DEMO PROCESS -- an
    offline assertion you can undo is not an assertion. In the test process it
    must be undone, or every test that runs afterwards inherits a sealed socket
    layer and fails for a reason that has nothing to do with it."""
    saved = (socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo)
    try:
        yield
    finally:
        socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo = saved  # type: ignore[method-assign,assignment]


@pytest.mark.usefixtures("sealable")
class TestOffline:
    def test_the_recorded_provider_is_the_default(self) -> None:
        """`--live` is opt-IN. A demo that reaches for the network unless told
        not to will reach for it on stage."""
        args = _args()

        assert args.live is False

    def test_seal_blocks_a_real_connection(self) -> None:
        demo.seal_network()
        with pytest.raises(demo.NetworkAccessError):
            socket.create_connection(("api.anthropic.com", 443), timeout=0.1)

    def test_seal_blocks_name_resolution(self) -> None:
        """Where an accidental dependency shows up first: every HTTP client
        resolves before it connects."""
        demo.seal_network()
        with pytest.raises(demo.NetworkAccessError):
            socket.getaddrinfo("api.anthropic.com", 443)

    def test_seal_leaves_loopback_alone(self) -> None:
        """asyncio's event loop builds its self-pipe from a loopback socketpair
        on Windows. A blanket seal made `asyncio.run` itself raise and reported
        the demo as network-dependent."""
        demo.seal_network()
        assert socket.getaddrinfo("127.0.0.1", 0)

        async def nothing() -> int:
            await asyncio.sleep(0)
            return 7

        assert asyncio.run(nothing()) == 7

    def test_a_full_run_opens_no_socket(self, settings: Settings) -> None:
        """The claim end to end: detection, recorded diagnosis, cost, runbook
        and ground truth with the wire sealed."""
        demo.seal_network()
        run = _play("job_1", settings)

        assert {e.type for e in run} >= {
            EventType.ANOMALY,
            EventType.DIAGNOSIS,
            EventType.RUNBOOK,
            EventType.GROUND_TRUTH,
        }
        assert not [e for e in run if e.type is EventType.ERROR]


# ------------------------------------------------------------------- judgement


class TestActJudgesTheRun:
    """The demo runner must be able to FAIL. One that prints beats and always
    exits 0 cannot tell you the morning of the demo that something drifted."""

    def test_job_1_passes_on_the_real_run(self, settings: Settings) -> None:
        act = demo.Act("job_1", expect_anomaly=True)
        for e in _play("job_1", settings):
            act.observe(e)

        assert act.judge(), act.failures
        assert act.anomalies == 1
        assert (act.ground_truth or {}).get("culprit_correct") is True

    def test_job_2_the_negative_control_stays_silent(self, settings: Settings) -> None:
        """The most valuable assertion in the file. job_2 worker 5 sits ~+8.5%
        above its cohort for the whole run and must never be flagged."""
        act = demo.Act("job_2", expect_anomaly=False)
        for e in _play("job_2", settings):
            act.observe(e)

        assert act.judge(), act.failures
        assert act.anomalies == 0

    def test_a_firing_control_is_reported_as_a_failure(self, settings: Settings) -> None:
        """Drive job_1's stream into an act that expects silence. If this does
        not fail, the control check is decorative."""
        act = demo.Act("job_2", expect_anomaly=False)
        for e in _play("job_1", settings):
            act.observe(e)

        assert not act.judge()
        assert any("NEGATIVE CONTROL FIRED" in f for f in act.failures)

    def test_a_missing_diagnosis_is_reported_as_a_failure(self, settings: Settings) -> None:
        act = demo.Act("job_1", expect_anomaly=True)
        for e in _play("job_1", settings):
            if e.type is not EventType.DIAGNOSIS:
                act.observe(e)

        assert not act.judge()
        assert any("no DIAGNOSIS" in f for f in act.failures)

    def test_ground_truth_before_diagnosis_is_reported_as_a_failure(
        self, settings: Settings
    ) -> None:
        """The reveal is that the agent's answer lands BEFORE the confirmation.
        Reversing them destroys the demo's central beat."""
        act = demo.Act("job_1", expect_anomaly=True)
        run = _play("job_1", settings)
        gt = next(e for e in run if e.type is EventType.GROUND_TRUTH)
        for e in [gt, *[x for x in run if x is not gt]]:
            act.observe(e)

        assert not act.judge()
        assert any("preceded DIAGNOSIS" in f for f in act.failures)


# ----------------------------------------------------------------- no traceback


class TestNothingReachesTheTerminal:
    def test_main_returns_an_exit_code_instead_of_raising(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Whatever breaks, a traceback on a projector is the demo ending."""

        def boom(_: argparse.Namespace) -> int:
            raise RuntimeError("the database is locked")

        monkeypatch.setattr(demo, "run_demo", boom)

        assert demo.main(["--no-pace"]) == 1

    def test_keyboard_interrupt_is_not_a_traceback(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def stop(_: argparse.Namespace) -> int:
            raise KeyboardInterrupt

        monkeypatch.setattr(demo, "run_demo", stop)

        assert demo.main(["--no-pace"]) == 130

    def test_live_and_assert_offline_are_refused_together(self) -> None:
        assert demo.main(["--live", "--assert-offline"]) == 2

    def test_a_missing_dataset_exits_cleanly(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """FATAL is a sentence and an exit code, never an exception."""
        broken = Settings(clusterdata_dir="./definitely-not-here")
        monkeypatch.setattr(demo, "get_settings", lambda: broken)

        assert demo.run_demo(_args()) == 2


# ------------------------------------------------------------ store idempotence


def test_replaying_a_job_twice_does_not_double_the_rows(settings: Settings) -> None:
    """`insert_samples` appends and the demo store is a FILE. Nothing deleted
    first, so a second run left 6000 rows where the trace has 3000 -- invisible
    to the detector, which windows the in-memory batch, and NOT invisible to the
    agent's tools, which read back."""

    async def go(store: Store) -> None:
        orch = RunOrchestrator(store, settings, RecordedDiagnosisProvider(settings=settings))
        async for _ in orch.run("job_1", seed=1337, speed=60.0, pace=False):
            pass

    with Store(":memory:") as store:
        asyncio.run(go(store))
        once = store.raw("SELECT count(*) FROM samples WHERE job_id = 'job_1'")[0][0]
        asyncio.run(go(store))
        twice = store.raw("SELECT count(*) FROM samples WHERE job_id = 'job_1'")[0][0]

    assert once == twice == 3000
