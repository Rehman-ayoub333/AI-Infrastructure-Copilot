"""THE FOUR ACCEPTANCE CASES, end to end on the real trace.

test_persistence.py drives the scorer with synthetic sequences, which is the
right way to test the logic. This file is the other half: it proves the whole
path -- adapter, windowing, divergence, persistence -- reproduces the Phase 0
gate's result on the actual files.

Both halves are necessary. Synthetic tests can pass against an implementation
that never reads a file correctly; a real-data test can pass by accident on one
job. Together they pin the behaviour.

If any of the four fails, STOP and fix before proceeding. They are the product.
"""

from __future__ import annotations

import pytest

from copilot.config import get_settings
from copilot.detect.pipeline import DetectorPipeline
from copilot.models import Anomaly, AnomalyClass
from copilot.replay.adapters.minibatch import MiniBatchAdapter

SETTINGS = get_settings()

pytestmark = pytest.mark.skipif(
    not (SETTINGS.minibatch_dir / "job_1_norm.csv").exists(),
    reason="cluster trace not present at COPILOT_CLUSTERDATA_DIR",
)


def detect(job: str) -> list[Anomaly]:
    samples = list(MiniBatchAdapter(SETTINGS.minibatch_dir, job).iter_samples())
    return DetectorPipeline(SETTINGS).run(samples)


@pytest.fixture(scope="module")
def job_1() -> list[Anomaly]:
    return detect("job_1")


@pytest.fixture(scope="module")
def job_2() -> list[Anomaly]:
    return detect("job_2")


def silent(anomalies: list[Anomaly], rank: int) -> list[Anomaly]:
    return [
        a for a in anomalies if a.suspect_rank == rank and a.anomaly_class == AnomalyClass.SILENT
    ]


def loud(anomalies: list[Anomaly], rank: int) -> list[Anomaly]:
    return [a for a in anomalies if a.suspect_rank == rank and a.anomaly_class == AnomalyClass.LOUD]


class TestTheFourAcceptanceCases:
    def test_case1_job_1_worker_0_is_a_silent_straggler(self, job_1: list[Anomaly]) -> None:
        """The demo hero. Onset between t=500 and t=1100.

        NOT worker 6 -- the dataset README points at worker 6, whose anomaly is
        loud and threshold-catchable. Following the README would have demoed the
        baseline's win (D-21).
        """
        hits = silent(job_1, 0)

        assert len(hits) == 1, f"expected exactly one SILENT emission, got {len(hits)}"
        a = hits[0]
        assert 500.0 <= a.onset_ts <= 1100.0, f"onset {a.onset_ts} outside [500, 1100]"
        # Measured: baseline 5.64%, run of exactly 3 windows starting at t=600.
        assert a.onset_ts == pytest.approx(600.0)
        assert a.context["baseline_divergence_pct"] == pytest.approx(5.64, abs=0.05)
        assert a.context["delta_pp"] > SETTINGS.straggler_delta_pct
        # TTD is a full three windows: we cannot know until the third closes.
        assert a.detected_ts - a.onset_ts == pytest.approx(360.0)

    def test_case2_job_1_worker_6_is_a_loud_transient(self, job_1: list[Anomaly]) -> None:
        """Around t=1800-1950. We detect this too, and we concede on stage that
        threshold alerting catches it as well."""
        hits = loud(job_1, 6)

        assert len(hits) == 1
        a = hits[0]
        assert 1800.0 <= a.onset_ts <= 1950.0, f"onset {a.onset_ts} outside [1800, 1950]"
        assert a.context["peak_ratio_to_cohort_median"] > SETTINGS.loud_transient_multiplier
        # Worker 6 must NOT also produce a silent straggler: the two paths are
        # separate, and a spike is not sustained degradation.
        assert silent(job_1, 6) == []

    def test_case3_job_1_worker_1_produces_nothing(self, job_1: list[Anomaly]) -> None:
        """Its spike clears the delta gate in a single window. Persistence kills
        it. A magnitude-only detector ranks this ABOVE the real straggler."""
        assert [a for a in job_1 if a.suspect_rank == 1] == []

    def test_case4_job_2_produces_zero_anomalies(self, job_2: list[Anomaly]) -> None:
        """The negative control, for the ENTIRE run, including worker 5.

        THIS IS THE TEST V-02 FAILED. Worker 5 sits at +8-9% above the cohort
        median for the whole job -- it is stably slow, not degrading. Level does
        not separate it from a real straggler; change does.
        """
        assert job_2 == [], f"negative control produced {len(job_2)} anomalies"

    def test_case4b_worker_5_really_is_above_the_absolute_floor(self) -> None:
        """Proves case 4 is a discrimination, not an absence of signal. If worker
        5 sat below the floor, staying silent would be trivial and would prove
        nothing about the delta rule."""
        samples = list(MiniBatchAdapter(SETTINGS.minibatch_dir, "job_2").iter_samples())
        pipeline = DetectorPipeline(SETTINGS)
        pipeline.run(samples)

        baseline_w5 = pipeline.scorer.baselines()[5]
        assert baseline_w5 is not None
        assert baseline_w5 > SETTINGS.straggler_min_divergence_pct, (
            "worker 5 must exceed the absolute floor for this test to mean anything"
        )


class TestPipelineHygiene:
    def test_job_1_detects_exactly_two_workers(self, job_1: list[Anomaly]) -> None:
        assert {a.suspect_rank for a in job_1} == {0, 6}

    def test_reset_makes_runs_independent(self) -> None:
        """A baseline leaking from job_1 into job_2 would silently invalidate the
        negative control -- the result the whole project rests on."""
        pipeline = DetectorPipeline(SETTINGS)

        pipeline.run(list(MiniBatchAdapter(SETTINGS.minibatch_dir, "job_1").iter_samples()))
        pipeline.reset()
        after = pipeline.run(list(MiniBatchAdapter(SETTINGS.minibatch_dir, "job_2").iter_samples()))

        assert after == []
        assert pipeline.scorer.baselines()[5] is not None  # job_2's own baseline

    def test_detection_is_reproducible(self) -> None:
        """Same input, same output. The demo is rehearsable only if this holds."""
        first = [(a.suspect_rank, a.onset_ts, a.score) for a in detect("job_1")]
        second = [(a.suspect_rank, a.onset_ts, a.score) for a in detect("job_1")]

        assert first == second
