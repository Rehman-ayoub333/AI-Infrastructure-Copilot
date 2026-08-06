"""Cost model tests — T-29. Pure function, table-driven.

This is the number on stage. It must be right, and the edge cases must not
produce anything embarrassing.

Note the unit: GPU-HOURS. Dollars are an optional overlay that only appears when
a price is configured together with its source. See `CostImpact` in models.py for
why, and `TestDollarsAreOptional` below for the behaviour.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from copilot.config import Settings
from copilot.economics.cost import compute_impact, degradation_from
from copilot.models import Anomaly, AnomalyClass, Metric, Severity

GPUS = 10


def anomaly(
    *,
    divergence_pct: float = 12.25,
    onset_ts: float | None = 600.0,
    detected_ts: float = 960.0,
    anomaly_class: AnomalyClass = AnomalyClass.SILENT,
    context: dict | None = None,
) -> Anomaly:
    return Anomaly(
        anomaly_id="persistence-job_1-600-rank0",
        detected_ts=detected_ts,
        onset_ts=onset_ts,
        detector="persistence",
        anomaly_class=anomaly_class,
        job_id="job_1",
        suspect_rank=0,
        metric=Metric.ITERATION_TIME_NORM,
        score=0.66,
        severity=Severity.CRITICAL,
        summary="test",
        context=context if context is not None else {"divergence_pct": divergence_pct},
    )


@pytest.fixture
def settings() -> Settings:
    """No price configured -- the default, and the demo's configuration."""
    return Settings(usd_per_gpu_hour=None)


@pytest.fixture
def priced() -> Settings:
    return Settings(usd_per_gpu_hour=2.0, usd_per_gpu_hour_source="test fixture, not a real price")


class TestDegradationIsMeasured:
    def test_zero_degradation_is_zero_cost(self, settings: Settings) -> None:
        impact = compute_impact(anomaly(divergence_pct=0.0), GPUS, 3000.0, settings)

        assert impact.degradation_factor == 0.0
        assert impact.burn_rate_gpu_hours_per_min == 0.0
        assert impact.elapsed_waste_gpu_hours == 0.0
        assert impact.projected_waste_gpu_hours == 0.0

    def test_measured_divergence_becomes_the_factor(self, settings: Settings) -> None:
        impact = compute_impact(anomaly(divergence_pct=12.25), GPUS, 960.0, settings)

        assert impact.degradation_factor == pytest.approx(0.1225)

    def test_total_stall_caps_at_full_burn(self, settings: Settings) -> None:
        """degradation_factor must clamp to 1.0. A '>100% degraded' figure on a
        projector is a credibility loss you cannot recover from."""
        impact = compute_impact(anomaly(divergence_pct=450.0), GPUS, 3000.0, settings)

        assert impact.degradation_factor == 1.0

    def test_negative_divergence_clamps_to_zero(self, settings: Settings) -> None:
        """A worker FASTER than the cohort has not wasted negative capacity. A
        meter that ticks backwards is worse than one that reads zero."""
        impact = compute_impact(anomaly(divergence_pct=-8.0), GPUS, 3000.0, settings)

        assert impact.degradation_factor == 0.0

    def test_loud_ratio_is_read_as_a_ratio_not_a_percentage(self, settings: Settings) -> None:
        """LOUD anomalies carry `peak_ratio_to_cohort_median` -- 2.35 means 2.35x,
        so the lost fraction is 1.35 (clamped to 1.0). Reading 2.35 as if it were
        the SILENT percentage would give 0.0235: a 2% figure for a worker running
        at less than half cohort speed."""
        loud = anomaly(
            anomaly_class=AnomalyClass.LOUD,
            context={"peak_ratio_to_cohort_median": 1.4},
        )

        assert degradation_from(loud) == pytest.approx(0.4)

    def test_loud_at_cohort_speed_is_zero(self, settings: Settings) -> None:
        loud = anomaly(
            anomaly_class=AnomalyClass.LOUD, context={"peak_ratio_to_cohort_median": 1.0}
        )

        assert degradation_from(loud) == 0.0


class TestTheWholeCohortPays:
    def test_burn_rate_scales_with_gpu_count(self, settings: Settings) -> None:
        """The whole job is impaired, not just the bad GPU -- that's the
        synchronous collective argument and it's what makes the number large."""
        small = compute_impact(anomaly(), 4, 960.0, settings)
        large = compute_impact(anomaly(), 40, 960.0, settings)

        assert large.burn_rate_gpu_hours_per_min == pytest.approx(
            small.burn_rate_gpu_hours_per_min * 10
        )

    def test_burn_rate_is_cohort_times_degradation_per_hour(self, settings: Settings) -> None:
        """10 GPUs at 12.25% degraded waste 1.225 GPU-hours per wall-clock hour."""
        impact = compute_impact(anomaly(divergence_pct=12.25), GPUS, 960.0, settings)

        assert impact.burn_rate_gpu_hours_per_min * 60 == pytest.approx(1.225)

    def test_elapsed_grows_with_time(self, settings: Settings) -> None:
        early = compute_impact(anomaly(), GPUS, 1200.0, settings)
        late = compute_impact(anomaly(), GPUS, 4800.0, settings)

        assert late.elapsed_waste_gpu_hours > early.elapsed_waste_gpu_hours

    def test_elapsed_measured_from_onset_not_detection(self, settings: Settings) -> None:
        """Onset is t=600 and detection is t=960. Billing from detection would
        silently forgive the 360 s the detector spent confirming persistence."""
        impact = compute_impact(anomaly(onset_ts=600.0), GPUS, 1200.0, settings)

        expected_min = (1200.0 - 600.0) / 60.0
        assert impact.elapsed_waste_gpu_hours == pytest.approx(
            impact.burn_rate_gpu_hours_per_min * expected_min
        )


class TestEstimatedFlag:
    def test_projected_waste_sets_estimated_flag(self, settings: Settings) -> None:
        """Anything derived from the assumed checkpoint interval MUST set
        estimated=True."""
        impact = compute_impact(anomaly(), GPUS, 1200.0, settings)

        assert impact.projected_waste_gpu_hours > 0
        assert impact.estimated is True

    def test_zero_degradation_needs_no_asterisk(self, settings: Settings) -> None:
        """Nothing was projected, so nothing was assumed."""
        impact = compute_impact(anomaly(divergence_pct=0.0), GPUS, 1200.0, settings)

        assert impact.estimated is False

    def test_missing_onset_falls_back_and_flags_estimated(self, settings: Settings) -> None:
        impact = compute_impact(anomaly(onset_ts=None), GPUS, 1200.0, settings)

        assert impact.estimated is True
        expected_min = (1200.0 - 960.0) / 60.0
        assert impact.elapsed_waste_gpu_hours == pytest.approx(
            impact.burn_rate_gpu_hours_per_min * expected_min
        )

    def test_now_before_onset_does_not_go_negative(self, settings: Settings) -> None:
        """Clock skew or a replay seek must not produce a negative meter."""
        impact = compute_impact(anomaly(onset_ts=600.0), GPUS, 100.0, settings)

        assert impact.elapsed_waste_gpu_hours == 0.0


class TestDollarsAreOptional:
    """The headline unit is GPU-hours because no GPU-hour price is cited
    anywhere in this repo -- DATA_ANALYSIS.md B-07 has said "still a placeholder"
    from the start. The old default of $2.50/GPU-hour had no source and silently
    multiplied every figure on screen."""

    def test_no_price_means_no_dollars(self, settings: Settings) -> None:
        impact = compute_impact(anomaly(), GPUS, 1200.0, settings)

        assert impact.usd_per_gpu_hour is None
        assert impact.burn_rate_usd_per_min is None
        assert impact.elapsed_waste_usd is None
        assert impact.has_dollars is False

    def test_gpu_hours_are_reported_regardless(self, settings: Settings) -> None:
        """Losing dollars must not lose the measurement underneath them."""
        impact = compute_impact(anomaly(), GPUS, 1200.0, settings)

        assert impact.elapsed_waste_gpu_hours > 0
        assert impact.burn_rate_gpu_hours_per_min > 0

    def test_a_configured_price_overlays_dollars(self, priced: Settings) -> None:
        impact = compute_impact(anomaly(), GPUS, 1200.0, priced)

        assert impact.has_dollars is True
        assert impact.burn_rate_usd_per_min == pytest.approx(
            impact.burn_rate_gpu_hours_per_min * 2.0
        )
        assert impact.price_source == "test fixture, not a real price"

    def test_any_dollar_figure_is_estimated(self, priced: Settings) -> None:
        """A price is an input we did not measure, so everything downstream of it
        is an estimate even when the GPU-hours are exact."""
        impact = compute_impact(anomaly(divergence_pct=0.0), GPUS, 1200.0, priced)

        assert impact.estimated is True

    def test_a_price_without_a_source_is_refused(self) -> None:
        """The failure mode this whole change exists to prevent: a
        plausible-looking number that nobody can trace."""
        with pytest.raises(ValidationError, match="SOURCE"):
            Settings(usd_per_gpu_hour=2.50)

    def test_a_price_with_a_source_is_accepted(self) -> None:
        s = Settings(usd_per_gpu_hour=2.50, usd_per_gpu_hour_source="AWS p3.2xlarge on-demand")

        assert s.usd_per_gpu_hour == 2.50
