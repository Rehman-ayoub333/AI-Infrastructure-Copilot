"""Benchmark harness tests.

T-16. The harness is the credibility artifact; these tests make sure it is
measuring what it claims to measure.

The failures that matter here are the ones that would make it quietly generous to
us: a deadline that is symmetric for our detections but not the baseline's, a TTD
measured from the wrong instant, or a control job whose false positives are
counted differently for each system.
"""

from __future__ import annotations

import pytest

from copilot.bench.baseline import SWEEP_MAX, SWEEP_MIN, ThresholdBaseline, sweep
from copilot.bench.harness import CONTROL_JOB, run_benchmark, score_system
from copilot.bench.labels import derivation_method
from copilot.config import Settings, get_settings
from copilot.models import (
    Anomaly,
    AnomalyClass,
    FaultClass,
    IncidentLabel,
    Metric,
    Severity,
    TelemetrySample,
)

SETTINGS = get_settings()
needs_dataset = pytest.mark.skipif(
    not (SETTINGS.minibatch_dir / "job_1_norm.csv").exists(),
    reason="cluster trace not present at COPILOT_CLUSTERDATA_DIR",
)


def label(
    *, onset: float, deadline: float, rank: int, cls: AnomalyClass = AnomalyClass.SILENT
) -> IncidentLabel:
    return IncidentLabel(
        incident_id=f"t-{rank}-{onset:.0f}",
        source="minibatch:job_x",
        onset_ts=onset,
        detect_deadline_ts=deadline,
        anomaly_class=cls,
        fault_class=FaultClass.SILENT_STRAGGLER,
        culprit_rank=rank,
        derived=True,
        derivation_method="test",
    )


def anomaly(*, detected: float, rank: int, job: str = "job_x") -> Anomaly:
    return Anomaly(
        anomaly_id=f"a-{rank}-{detected:.0f}",
        detected_ts=detected,
        onset_ts=detected,
        detector="test",
        anomaly_class=AnomalyClass.SILENT,
        job_id=job,
        suspect_rank=rank,
        metric=Metric.ITERATION_TIME_NORM,
        score=0.5,
        severity=Severity.WARNING,
        summary="x",
    )


class TestScoring:
    def test_ttd_is_measured_from_label_onset_not_detection(self) -> None:
        """TTD must be detected_ts - LABEL onset. Measuring from the detector's
        own idea of onset would let a system improve its score by redefining when
        the incident started."""
        labels = [label(onset=600.0, deadline=1200.0, rank=0)]
        detections = {"job_x": [anomaly(detected=960.0, rank=0)]}

        results, scores = score_system("copilot", detections, labels)

        assert results[0].time_to_detect_s == pytest.approx(360.0)
        assert scores[AnomalyClass.SILENT].median_ttd_s == pytest.approx(360.0)

    def test_deadline_is_symmetric_across_systems(self) -> None:
        """The same detection at the same instant must score identically for both
        systems. Any asymmetry here invalidates the whole comparison."""
        labels = [label(onset=600.0, deadline=1200.0, rank=0)]
        detections = {"job_x": [anomaly(detected=1100.0, rank=0)]}

        ours, _ = score_system("copilot", detections, labels)
        theirs, _ = score_system("baseline", detections, labels)

        assert ours[0].detected is True
        assert theirs[0].detected is True
        assert ours[0].time_to_detect_s == theirs[0].time_to_detect_s

    def test_detection_after_deadline_is_a_miss(self) -> None:
        labels = [label(onset=600.0, deadline=1200.0, rank=0)]
        late = {"job_x": [anomaly(detected=1200.1, rank=0)]}

        results, scores = score_system("copilot", late, labels)

        assert results[0].detected is False
        assert scores[AnomalyClass.SILENT].detected == 0

    def test_detection_exactly_on_deadline_counts(self) -> None:
        """Boundary is inclusive, and inclusive for both systems."""
        labels = [label(onset=600.0, deadline=1200.0, rank=0)]
        on_time = {"job_x": [anomaly(detected=1200.0, rank=0)]}

        assert score_system("copilot", on_time, labels)[0][0].detected is True
        assert score_system("baseline", on_time, labels)[0][0].detected is True

    def test_detection_before_onset_does_not_count(self) -> None:
        """A firing that pre-dates the incident is not a detection of it -- that
        is how a permanently-alerting threshold would score a free win."""
        labels = [label(onset=600.0, deadline=1200.0, rank=0)]
        early = {"job_x": [anomaly(detected=1.0, rank=0)]}

        assert score_system("baseline", early, labels)[0][0].detected is False

    def test_wrong_rank_is_not_a_detection(self) -> None:
        labels = [label(onset=600.0, deadline=1200.0, rank=0)]
        other = {"job_x": [anomaly(detected=700.0, rank=4)]}

        assert score_system("copilot", other, labels)[0][0].detected is False

    def test_classes_are_scored_separately(self) -> None:
        labels = [
            label(onset=600.0, deadline=1200.0, rank=0, cls=AnomalyClass.SILENT),
            label(onset=600.0, deadline=1200.0, rank=1, cls=AnomalyClass.LOUD),
        ]
        detections = {"job_x": [anomaly(detected=700.0, rank=0)]}

        _, scores = score_system("copilot", detections, labels)

        assert scores[AnomalyClass.SILENT].detected == 1
        assert scores[AnomalyClass.LOUD].detected == 0
        assert scores[AnomalyClass.LOUD].total == 1

    def test_baseline_gets_no_fault_class_credit(self) -> None:
        """It never attempts classification. Reported N/A rather than scored 0,
        which would imply it tried and failed."""
        labels = [label(onset=600.0, deadline=1200.0, rank=0)]
        detections = {"job_x": [anomaly(detected=700.0, rank=0)]}

        assert score_system("baseline", detections, labels)[0][0].correct_fault_class is False
        assert score_system("copilot", detections, labels)[0][0].correct_fault_class is True


class TestBaselineFairness:
    @staticmethod
    def samples(values: list[float], rank: int = 0) -> list[TelemetrySample]:
        return [
            TelemetrySample(
                ts=float(i * 10),
                node_id="n",
                rank=rank,
                job_id="job_x",
                metric=Metric.ITERATION_TIME_NORM,
                value=v,
            )
            for i, v in enumerate(values)
        ]

    def test_fires_on_rising_edges_not_once_per_rank_forever(self) -> None:
        """An earlier version latched on the first crossing ever, which made the
        baseline structurally unable to match a later label -- penalising it for
        our bookkeeping rather than for threshold alerting."""
        detector = ThresholdBaseline(500.0)
        samples = self.samples([600.0, 400.0, 600.0])  # over, recover, over

        assert len(detector.evaluate_samples(samples)) == 2

    def test_sustained_breach_is_one_alert_not_many(self) -> None:
        """Counting every sample over the line would inflate the baseline's
        false-positive count -- the same dishonesty pointing the other way."""
        detector = ThresholdBaseline(500.0)

        assert len(detector.evaluate_samples(self.samples([600.0] * 20))) == 1

    def test_sweep_covers_the_documented_range(self) -> None:
        _, results = sweep({"job_x": self.samples([450.0, 950.0])}, [], SETTINGS, "__none__")

        assert results[0].threshold == SWEEP_MIN
        assert results[-1].threshold == SWEEP_MAX

    def test_sweep_picks_the_best_f1_not_a_convenient_threshold(self) -> None:
        """The whole comparison rests on the baseline being shown at its optimum."""
        samples = {"job_x": self.samples([400.0, 400.0, 900.0, 400.0])}
        labels = [label(onset=20.0, deadline=620.0, rank=0)]

        best, results = sweep(samples, labels, SETTINGS, "__none__")

        assert best.f1 == max(r.f1 for r in results)
        assert best.true_positives == 1


def test_derivation_method_reflects_live_config() -> None:
    """A label that misstates how it was produced still looks reproducible. This
    is the D-24 drift, one level up. Cheap enough to stay in test-fast."""
    method = derivation_method(SETTINGS)

    assert f"first {SETTINGS.straggler_baseline_windows} windows" in method
    assert f"> {SETTINGS.straggler_delta_pct}pp" in method


@pytest.fixture(scope="module")
def summary() -> dict:
    """One benchmark run shared by the whole class -- it takes ~7s."""
    return run_benchmark(SETTINGS)[1]


@needs_dataset
@pytest.mark.integration
class TestEndToEnd:
    """Full-pipeline assertions. Marked integration per CLAUDE.md, so they run in
    `make test` rather than `make test-fast` -- a 7s benchmark run would eat most
    of the 10s fast budget on its own."""

    def test_benchmark_runs_within_budget(self, summary: dict) -> None:
        assert summary["elapsed_s"] < 180, "budget is 3 minutes"

    def test_copilot_has_zero_false_positives_on_the_control(self, summary: dict) -> None:
        """The headline honesty metric. No label derivation is involved: we count
        detections on the job the dataset authors describe as clean."""
        assert summary["control_false_positives"]["copilot"] == 0
        assert summary["corpus"]["per_job"][CONTROL_JOB] == 0

    def test_baseline_cannot_isolate_worker_0_even_with_hindsight(self, summary: dict) -> None:
        """If a per-job hindsight-tuned threshold caught job_1 worker 0, the core
        claim would be false and the project would need reassessing."""
        oracle = summary["baseline"]["per_job_oracle"]["job_1"]

        assert 0 in oracle["silent_labels"]
        assert 0 not in oracle["silent_detected"]

    def test_conceded_cases_are_named_not_gestured_at(self, summary: dict) -> None:
        """Claiming to concede a class while winning it 6/6 is false modesty."""
        assert "job_1-w6-1811-loud" in summary["conceded_to_baseline"]

    def test_results_carry_config_and_provenance(self, summary: dict) -> None:
        repro = summary["reproducibility"]

        assert repro["config"]["straggler_delta_pct"] == SETTINGS.straggler_delta_pct
        assert repro["dataset_checksums"]
        assert summary["cross_check"]["jobs_checked"] == 4


def test_settings_are_not_mutated_by_a_benchmark_run(settings: Settings) -> None:
    """A run that quietly retuned config would make every later number a
    different experiment."""
    before = settings.model_dump()
    ThresholdBaseline(500.0, settings)

    assert settings.model_dump() == before
