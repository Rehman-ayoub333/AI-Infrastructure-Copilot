"""Baseline fairness tests.

FT-15. These tests exist to protect the benchmark's credibility, not the
baseline's feelings. If the baseline is crippled, our numbers mean nothing --
and this audience has personally configured exactly this alerting.

THESE SPENT THE PROJECT AS `pytest.skip("T-36")`. T-36 is not in the roadmap at
all; the module they guard is T-13, which shipped in Phase 2. So the tests
protecting the benchmark's fairness -- the single most attackable claim we make
-- had never run.

TWO OF THE ORIGINAL FIVE WERE UNIMPLEMENTABLE AND ARE DELETED, not stubbed:
`test_detects_obvious_thermal_fault` and `test_detects_ecc_storm` named
THERMAL_THROTTLE and ECC_STORM, which the data-analysis pass removed because the
trace has no temperature and no ECC columns (D-17). The honest replacement is
`test_detects_the_loud_transient_we_concede`: conceding a class we do not own is
what makes the rest of the benchmark credible.
"""

from __future__ import annotations

import pytest

from copilot.bench.baseline import NAME, ThresholdBaseline, sweep
from copilot.bench.labels import derive_all
from copilot.config import get_settings
from copilot.models import AnomalyClass
from copilot.replay.adapters.minibatch import MiniBatchAdapter

SETTINGS = get_settings()

pytestmark = pytest.mark.skipif(
    not (SETTINGS.minibatch_dir / "job_1_norm.csv").exists(),
    reason="cluster trace not present at COPILOT_CLUSTERDATA_DIR",
)

JOBS = ("job_1", "job_2", "job_3", "job_4")


@pytest.fixture(scope="module")
def samples_by_job() -> dict:
    return {job: list(MiniBatchAdapter(SETTINGS.minibatch_dir, job).iter_samples()) for job in JOBS}


@pytest.fixture(scope="module")
def labels():
    return derive_all()


class TestThresholdBaseline:
    def test_detects_the_loud_transient_we_concede(self, samples_by_job: dict) -> None:
        """The baseline MUST catch the easy case. If it doesn't, we crippled it
        and every comparison downstream is worthless.

        job_1 worker 6 spikes above 2x the cohort median. A static threshold is
        exactly the right tool for that, and we say so on stage.
        """
        alerts = ThresholdBaseline(700.0).evaluate_samples(samples_by_job["job_1"])

        assert alerts, "the baseline caught nothing at all -- it has been crippled"
        assert 6 in {a.suspect_rank for a in alerts}

    def test_structurally_misses_silent_straggler(self, samples_by_job: dict) -> None:
        """The load-bearing result: with fair thresholds and a generous deadline,
        a sustained ~10% divergence never separates from the cohort by an
        absolute line. Demonstrate it -- do not simulate it, and do not assert it
        in a slide without this test behind it.

        The demonstration: at EVERY threshold that catches worker 0, the healthy
        cohort is already crossing too. There is no line that isolates it.
        """
        job_1 = samples_by_job["job_1"]
        isolating = []
        for threshold in range(400, 901, 20):
            alerts = ThresholdBaseline(float(threshold)).evaluate_samples(job_1)
            ranks = {a.suspect_rank for a in alerts}
            if 0 in ranks and ranks == {0}:
                isolating.append(threshold)

        assert isolating == [], (
            f"a threshold DOES isolate worker 0: {isolating}. If this ever passes, "
            "the central claim is wrong and the demo must be rebuilt around it."
        )

    def test_thresholds_are_config_driven(self) -> None:
        """No hardcoded thresholds. They must be visible and defensible in
        config.py, because someone will ask what they were."""
        assert SETTINGS.baseline_util_threshold_pct > 0
        assert SETTINGS.detect_deadline_s > 0
        # The class takes its threshold as an argument -- it does not reach for
        # a literal of its own.
        assert ThresholdBaseline(820.0).threshold == 820.0

    def test_false_positive_rate_on_healthy_is_measured(self, samples_by_job: dict, labels) -> None:
        """We report the baseline's false positives too. Reporting only our own
        would be the same dishonesty we're accusing threshold alerting of."""
        best, all_results = sweep(samples_by_job, labels, SETTINGS)

        assert all_results, "sweep produced no results to report"
        assert all(r.control_false_positives >= 0 for r in all_results)
        # The measured headline: the best-F1 threshold still fires repeatedly on
        # the negative control. That number goes on the slide.
        assert best.control_false_positives > 0, (
            "a baseline with zero false positives on job_2 would be suspiciously "
            "good -- check the control job is actually being scored"
        )

    def test_baseline_is_scored_at_its_own_optimum(self, samples_by_job: dict, labels) -> None:
        """We hand the baseline its BEST threshold, not a convenient one. An
        unfair benchmark is worthless, and this is the first thing a judge who
        runs alerting for a living will probe."""
        best, all_results = sweep(samples_by_job, labels, SETTINGS)

        assert all_results
        assert best.f1 == max(r.f1 for r in all_results)

    def test_alerts_on_rising_edges_not_every_sample(self, samples_by_job: dict) -> None:
        """Counting every over-threshold sample would inflate the baseline's
        false positives and flatter us. One sustained breach is ONE page."""
        job_1 = samples_by_job["job_1"]
        alerts = ThresholdBaseline(500.0).evaluate_samples(job_1)
        over = [
            s
            for s in job_1
            if s.value > 500.0 and s.rank is not None and s.metric.value == "iteration_time_norm"
        ]

        assert alerts
        assert over
        assert len(alerts) < len(over), (
            "one alert per sample over the line -- that is not how alerting works "
            "and it would understate the baseline"
        )

    def test_every_alert_is_attributed_and_named(self, samples_by_job: dict) -> None:
        alerts = ThresholdBaseline(700.0).evaluate_samples(samples_by_job["job_1"])

        assert alerts
        for a in alerts:
            assert a.detector == NAME
            assert a.suspect_rank is not None
            assert a.anomaly_class is AnomalyClass.LOUD
            assert a.context["threshold"] == 700.0
