"""Replay determinism and adapter tests.

Determinism is what makes the demo safe. If these pass, `make demo` produces an
identical run every time, and you can rehearse against exactly what the judges see.

The synthetic-scenario tests that used to live here were deleted with
replay/scenarios.py -- real data carries the demo now, so "does the injected
fault match the label" has no injected fault to check.
"""

from __future__ import annotations

import pytest

from copilot.config import get_settings
from copilot.models import Metric
from copilot.replay.adapters.minibatch import MiniBatchAdapter
from copilot.replay.engine import ReplayClock, ReplayEngine

SETTINGS = get_settings()
needs_dataset = pytest.mark.skipif(
    not (SETTINGS.minibatch_dir / "job_1_norm.csv").exists(),
    reason="cluster trace not present at COPILOT_CLUSTERDATA_DIR",
)


@needs_dataset
class TestMiniBatchAdapter:
    def test_job_1_shape_is_exactly_as_measured(self) -> None:
        """3000 rows = 10 workers x 300 timestamps, t in [1, 2988]."""
        profile = MiniBatchAdapter(SETTINGS.minibatch_dir, "job_1").profile()

        assert profile.n_samples == 3000
        assert profile.n_workers == 10
        assert profile.n_timestamps == 300
        assert (profile.ts_min, profile.ts_max) == (1.0, 2988.0)
        assert not profile.is_ragged

    def test_job_1_yields_one_sample_per_row(self) -> None:
        samples = list(MiniBatchAdapter(SETTINGS.minibatch_dir, "job_1").iter_samples())

        assert len(samples) == 3000
        assert {s.rank for s in samples} == set(range(10))
        assert all(s.metric is Metric.ITERATION_TIME_NORM for s in samples)
        assert all(s.job_id == "job_1" for s in samples)

    def test_handles_ragged_job_2_without_raising(self) -> None:
        """job_2 has 2402 rows -- NOT divisible by 10 -- and its tail thins to a
        single worker. An adapter asserting a fixed cohort raises here, on the
        one job we most need to run (D-23)."""
        adapter = MiniBatchAdapter(SETTINGS.minibatch_dir, "job_2")
        profile = adapter.profile()

        assert profile.is_ragged
        assert profile.n_samples % 10 != 0
        assert profile.min_cohort_size < profile.max_cohort_size
        assert len(list(adapter.iter_samples())) == profile.n_samples

    def test_timestamps_are_monotonic(self) -> None:
        samples = list(MiniBatchAdapter(SETTINGS.minibatch_dir, "job_1").iter_samples())
        timestamps = [s.ts for s in samples]

        assert timestamps == sorted(timestamps)

    def test_node_id_is_a_rank_not_a_machine(self) -> None:
        """Substrate A has NO machine column. A node_id that looks like a host
        invites a join to Substrate B, and there is no join key (SYSTEM_DESIGN
        section 2)."""
        first = next(MiniBatchAdapter(SETTINGS.minibatch_dir, "job_1").iter_samples())

        assert "rank" in first.node_id
        assert first.device_id is None

    def test_missing_file_fails_fast_with_the_path(self, tmp_path) -> None:
        with pytest.raises(FileNotFoundError, match=r"job_1_norm\.csv"):
            list(MiniBatchAdapter(tmp_path, "job_1").iter_samples())


@needs_dataset
class TestReplayDeterminism:
    def test_same_seed_produces_identical_stream(self) -> None:
        """This is the test that makes the demo rehearsable."""

        def run(seed: int) -> list:
            adapter = MiniBatchAdapter(SETTINGS.minibatch_dir, "job_1")
            return list(ReplayEngine(adapter.iter_samples(), speed=60.0, seed=seed).run())

        assert run(1337) == run(1337)

    def test_replay_preserves_every_sample(self) -> None:
        """The engine paces the stream; it must not filter or reorder it."""
        adapter = MiniBatchAdapter(SETTINGS.minibatch_dir, "job_1")
        direct = list(adapter.iter_samples())
        replayed = list(ReplayEngine(iter(direct), speed=60.0, seed=1337).run())

        assert replayed == direct

    def test_straggler_divergence_is_below_threshold_alerting(self) -> None:
        """The real slowdown must be small enough that a static threshold does
        NOT isolate it. If a threshold would fire, the scenario proves nothing
        and the whole demo premise collapses. Assert it explicitly.

        Measured (VALIDATION_REPORT section 6.5): no threshold in 400-900 fires
        on worker 0 without also firing on healthy workers.
        """
        samples = list(MiniBatchAdapter(SETTINGS.minibatch_dir, "job_1").iter_samples())
        by_rank: dict[int, list[float]] = {}
        for s in samples:
            by_rank.setdefault(s.rank, []).append(s.value)

        isolating = []
        for threshold in range(400, 901, 20):
            w0_hits = sum(v > threshold for v in by_rank[0])
            other_hits = sum(v > threshold for r, vs in by_rank.items() if r != 0 for v in vs)
            if w0_hits > 0 and other_hits == 0:
                isolating.append(threshold)

        assert isolating == [], f"a static threshold isolates worker 0 at {isolating}"


class TestReplayClock:
    def test_sleep_scales_with_speed(self) -> None:
        clock = ReplayClock(start_ts=0.0, speed=60.0)

        assert clock.advance_to(60.0) == pytest.approx(1.0)
        assert clock.now == pytest.approx(60.0)

    def test_never_returns_negative_sleep(self) -> None:
        """Trace time can jump backwards across a ragged boundary; a negative
        sleep would make the caller busy-spin."""
        clock = ReplayClock(start_ts=100.0, speed=60.0)

        assert clock.advance_to(50.0) == 0.0
        assert clock.now == pytest.approx(100.0)
