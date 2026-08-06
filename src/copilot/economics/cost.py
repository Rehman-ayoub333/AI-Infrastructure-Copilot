"""The waste meter — T-27.

Judges remember numbers. This module is why. It is also the module most likely to
be challenged from the floor, so every input must be defensible: measured where
possible, flagged as estimated where not.

THE UNIT IS GPU-HOURS, NOT DOLLARS. The full argument lives on `CostImpact` in
models.py; the short version is that wasted GPU-hours are measured from the trace
while a dollar price is not in the trace at all, and rule 0 does not make an
exception for the number the demo most wants to be big. Dollars appear only if an
operator configures a price together with its source.

NEVER hardcode a demo number here. If you find yourself wanting to, the fix is to
measure it properly.
"""

from __future__ import annotations

import structlog

from copilot.config import Settings, get_settings
from copilot.models import Anomaly, AnomalyClass, CostImpact

log = structlog.get_logger(__name__)

#: Below this, report zero rather than a long tail of rounding noise. A meter
#: that reads "0.0001 GPU-hours wasted" invites the question of whether anything
#: is wrong at all, which is the opposite of what it is for.
MIN_REPORTABLE_GPU_HOURS = 1e-6


def degradation_from(anomaly: Anomaly) -> float:
    """The measured fraction of throughput lost, clamped to [0, 1].

    SILENT: the detector already computed `divergence_pct` -- the suspect's median
    iteration time against the cohort median, as a percentage. A worker 12.25%
    slower wastes 0.1225 of the job's throughput.

    LOUD: `peak_ratio_to_cohort_median` is a RATIO (2.35 = 2.35x the cohort), so
    the lost fraction is ratio - 1. Reading the ratio as if it were the SILENT
    percentage would have reported 235% degradation, clamped to 100%, on an
    anomaly whose real cost is 135%-clamped-to-100%. Both clamp, which is exactly
    why this needs to be written down rather than discovered later.

    Clamping matters: a ">100% degraded" figure on a projector is a credibility
    loss you do not recover from inside a five-minute demo.
    """
    ctx = anomaly.context
    if anomaly.anomaly_class == AnomalyClass.LOUD:
        ratio = float(ctx.get("peak_ratio_to_cohort_median", 1.0))
        raw = ratio - 1.0
    else:
        raw = float(ctx.get("divergence_pct", 0.0)) / 100.0
    return max(0.0, min(1.0, raw))


def compute_impact(
    anomaly: Anomaly,
    gpu_count: int,
    now_ts: float,
    settings: Settings | None = None,
) -> CostImpact:
    """Convert measured degradation into wasted capacity.

    burn rate
        `gpu_count * degradation_factor` GPU-hours per hour, i.e. `/60` per minute.

        THE WHOLE COHORT PAYS, not just the bad GPU. In synchronous data-parallel
        training every rank blocks on the all-reduce, so the job runs at the
        slowest rank's pace and nine healthy GPUs idle while one lags. That is
        the synchronous-collective argument, it is what makes the number large,
        and it is the honest reading rather than an inflation of it.

    elapsed
        From `onset_ts` when the detector established one. Falls back to
        `detected_ts` -- which UNDERSTATES the waste, because detection lags
        onset by the persistence window -- and flags `estimated`.

    projected
        Additional loss if this goes undetected until the next checkpoint.
        Derived from `checkpoint_interval_min`, an ASSUMPTION, so any non-zero
        projection sets `estimated=True`.
    """
    s = settings or get_settings()
    estimated = False

    degradation = degradation_from(anomaly)

    onset = anomaly.onset_ts
    if onset is None:
        # Detection lags onset by the persistence window, so this is a floor on
        # the true waste, never an inflation of it. Still flagged.
        onset = anomaly.detected_ts
        estimated = True
        log.info("cost.onset_missing", anomaly_id=anomaly.anomaly_id)

    burn_per_min = gpu_count * degradation / 60.0
    elapsed_min = max(0.0, (now_ts - onset) / 60.0)
    elapsed_gpu_hours = burn_per_min * elapsed_min

    # Time left until the next checkpoint boundary. Work since the last
    # checkpoint is what a crash would actually cost.
    remaining_min = max(0.0, s.checkpoint_interval_min - (elapsed_min % s.checkpoint_interval_min))
    projected_gpu_hours = burn_per_min * remaining_min
    if projected_gpu_hours > MIN_REPORTABLE_GPU_HOURS:
        estimated = True  # checkpoint_interval_min is assumed, not measured

    impact = CostImpact(
        anomaly_id=anomaly.anomaly_id,
        gpu_count=gpu_count,
        degradation_factor=degradation,
        burn_rate_gpu_hours_per_min=burn_per_min,
        elapsed_waste_gpu_hours=_floor_noise(elapsed_gpu_hours),
        projected_waste_gpu_hours=_floor_noise(projected_gpu_hours),
        estimated=estimated,
    )
    return _with_dollars(impact, s)


def _floor_noise(value: float) -> float:
    return 0.0 if value < MIN_REPORTABLE_GPU_HOURS else value


def _with_dollars(impact: CostImpact, settings: Settings) -> CostImpact:
    """Overlay dollars ONLY when a price with a source is configured.

    `estimated` is forced True whenever this fires. A price is an input we did
    not measure, so by the rule on `CostImpact.estimated` every figure derived
    from it is an estimate -- even when the GPU-hours underneath it are exact.
    """
    price = settings.usd_per_gpu_hour
    if price is None:
        return impact

    return impact.model_copy(
        update={
            "usd_per_gpu_hour": price,
            "price_source": settings.usd_per_gpu_hour_source,
            "burn_rate_usd_per_min": impact.burn_rate_gpu_hours_per_min * price,
            "elapsed_waste_usd": impact.elapsed_waste_gpu_hours * price,
            "projected_waste_usd": impact.projected_waste_gpu_hours * price,
            "estimated": True,
        }
    )
