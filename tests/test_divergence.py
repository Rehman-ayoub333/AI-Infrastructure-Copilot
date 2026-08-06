"""Divergence detector tests -- measurement layer."""

from __future__ import annotations

import numpy as np
import pytest
from tests.conftest import BASE_VALUE, make_window

from copilot.config import Settings
from copilot.detect.divergence import DivergenceDetector
from copilot.models import Metric, TelemetrySample, Window


@pytest.fixture
def detector(settings: Settings) -> DivergenceDetector:
    return DivergenceDetector(settings)


def window_with_medians(medians: list[float], job_id: str = "job_test") -> Window:
    """A window where rank i has EXACTLY median `medians[i]` and nonzero variance.

    Values are symmetric about the median, so the median is exact regardless of
    the spread -- which lets a test pin cohort median and MAD precisely.
    """
    samples = []
    for rank, med in enumerate(medians):
        for i, delta in enumerate((-2.0, -1.0, 1.0, 2.0)):
            samples.append(
                TelemetrySample(
                    ts=float(i),
                    node_id=f"{job_id}:rank-{rank}",
                    rank=rank,
                    job_id=job_id,
                    metric=Metric.ITERATION_TIME_NORM,
                    value=med + delta,
                )
            )
    return Window(start_ts=0.0, end_ts=40.0, job_id=job_id, samples=samples)


class TestDivergenceDetector:
    def test_uses_median_and_mad_not_mean_and_stdev(self, detector: DivergenceDetector) -> None:
        """With one bad worker in ten, mean and stdev are both dragged by the
        outlier being measured. A mean-based implementation is a BUG."""
        window = window_with_medians([BASE_VALUE * 1.4] + [BASE_VALUE] * 9)
        result = detector.measure(window)

        values = [BASE_VALUE] * 9 + [BASE_VALUE * 1.4]
        assert result.cohort_median == pytest.approx(BASE_VALUE, rel=1e-6)
        assert result.cohort_median < float(np.mean(values))

        # Against the mean the outlier reads ~36%; against the median, 40%.
        # A mean-based implementation understates the very thing it measures.
        mean_based = (BASE_VALUE * 1.4 - np.mean(values)) / np.mean(values) * 100.0
        assert result.divergence_pct[0] == pytest.approx(40.0, abs=0.01)
        assert result.divergence_pct[0] > mean_based

    def test_recomputes_cohort_median_every_window(self, detector: DivergenceDetector) -> None:
        """The cohort drifts (461 -> 451 across job_1). A worker that fails to
        drift with it is anomalous although its absolute value looks normal.
        This is the entire mechanism."""
        # The cohort speeds up 20%; rank 0 holds its ABSOLUTE value constant.
        early = window_with_medians([BASE_VALUE] * 10)
        late = window_with_medians([BASE_VALUE] + [BASE_VALUE * 0.8] * 9)

        d_early = detector.measure(early).divergence_pct[0]
        d_late = detector.measure(late).divergence_pct[0]

        assert d_early == pytest.approx(0.0, abs=0.01)
        assert d_late == pytest.approx(25.0, abs=0.01)

        # Rank 0's raw value never moved -- only the cohort did. No static
        # threshold could see this; a drifting cohort median sees it plainly.
        early_raw = [s.value for s in early.samples if s.rank == 0]
        late_raw = [s.value for s in late.samples if s.rank == 0]
        assert early_raw == pytest.approx(late_raw)

    def test_abstains_below_min_cohort(
        self, detector: DivergenceDetector, settings: Settings
    ) -> None:
        """Ragged cohorts are real: job_2's tail thins to a single worker.
        Recount ranks EVERY window; do not assume a fixed size."""
        thin = make_window(cohort_size=settings.min_ranks_for_cohort - 1)
        result = detector.measure(thin)

        assert result.abstained
        assert result.divergence_pct == {}
        assert "min_ranks_for_cohort" in (result.reason or "")

        exact = make_window(cohort_size=settings.min_ranks_for_cohort)
        assert not detector.measure(exact).abstained

    def test_skips_zero_variance_workers(self, detector: DivergenceDetector) -> None:
        """job_2 has 10 held-value cells -- padding, not telemetry. Constant
        series drag MAD toward zero and produce spurious z-scores."""
        window = make_window(flat_ranks={7})
        result = detector.measure(window)

        assert 7 not in result.divergence_pct
        assert result.n_ranks == 9

    def test_abstains_when_too_many_workers_are_flat(
        self, detector: DivergenceDetector, settings: Settings
    ) -> None:
        """Dropping flat ranks can itself take the cohort below the floor. The
        detector must recount AFTER dropping, not before."""
        flat = set(range(settings.min_ranks_for_cohort + 3))
        result = detector.measure(make_window(flat_ranks=flat))

        assert result.abstained
        assert "dropped flat ranks" in (result.reason or "")

    def test_guards_zero_mad(self, detector: DivergenceDetector) -> None:
        """A perfectly uniform cohort gives MAD == 0. Must not divide.

        Every rank has the SAME median (so MAD is exactly zero) but nonzero
        variance (so nothing is dropped as flat) -- which is the only way to
        reach the guard rather than the abstain path.
        """
        result = detector.measure(window_with_medians([BASE_VALUE] * 10))

        assert result.cohort_mad == pytest.approx(0.0)
        assert result.modified_z == {}  # guarded, not inf/nan
        # Divergence is still well defined, and still zero.
        assert all(v == pytest.approx(0.0, abs=1e-9) for v in result.divergence_pct.values())

    def test_guards_zero_cohort_median(self, detector: DivergenceDetector) -> None:
        """Dividing by a zero cohort median would produce inf, which survives
        every downstream comparison and then fires on everything."""
        result = detector.measure(window_with_medians([0.0] * 10))

        assert result.abstained
        assert result.divergence_pct == {}
        assert "zero" in (result.reason or "")

    def test_returns_measurements_not_anomalies(self, detector: DivergenceDetector) -> None:
        """This module must not decide what a straggler is. Level alone flags
        the stably-slow worker on the control job."""
        window = make_window(offsets_pct={5: 9.0})
        result = detector.measure(window)

        assert isinstance(result.divergence_pct, dict)
        assert all(isinstance(v, float) for v in result.divergence_pct.values())
        # It reports the number and takes no position on it.
        assert result.divergence_pct[5] > 8.0
        assert not hasattr(result, "anomalies")

    def test_healthy_cohort_stays_near_zero(
        self, detector: DivergenceDetector, healthy_window: Window
    ) -> None:
        """The assertion that matters most: no divergence on healthy data."""
        result = detector.measure(healthy_window)
        assert not result.abstained
        assert max(abs(v) for v in result.divergence_pct.values()) < 3.0

    def test_evaluate_is_the_dict_view_of_measure(
        self, detector: DivergenceDetector, straggler_window: Window
    ) -> None:
        assert (
            detector.evaluate(straggler_window) == detector.measure(straggler_window).divergence_pct
        )
