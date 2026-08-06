"""The dollar meter.

Judges remember numbers. This module is why. It is also the module most likely to be
challenged from the floor, so every input must be defensible: measured where possible,
flagged as estimated where not.

NEVER hardcode a demo number here. If you find yourself wanting to, the fix is to
measure it properly.

TODO T-16: implement.
"""

from __future__ import annotations

from copilot.models import Anomaly, CostImpact, Window


def compute_impact(
    anomaly: Anomaly,
    window: Window,
    gpu_count: int,
    now_ts: float,
) -> CostImpact:
    """Convert measured degradation into dollars.

    degradation_factor
        MEASURED, not assumed. For a straggler in a synchronous collective, the whole
        job runs at the slowest rank's pace, so:
            degradation = (suspect_median - cohort_median) / cohort_median
        Take it from anomaly.context, which the detector already populated. Clamp to
        [0, 1] -- a >100% degradation figure on stage is embarrassing.

    burn_rate_usd_per_min
        gpu_count * usd_per_gpu_hour / 60 * degradation_factor
        The whole job is impaired, not just the bad GPU. That is the point of the
        synchronous-collective argument, and it is what makes the number large.

    elapsed_waste_usd
        burn_rate * (now_ts - onset_ts) / 60
        Use anomaly.onset_ts when available; fall back to detected_ts and set
        estimated=True.

    projected_waste_usd
        Additional loss if it goes undetected until the next checkpoint. Derived from
        checkpoint_interval_min, which is an assumption -> ALWAYS set estimated=True
        when this is non-zero.

    Set estimated=True if ANY input was assumed. The console must render an estimated
    figure differently from a measured one. Being visibly careful about this earns
    more credit with an infrastructure audience than a bigger number would.
    """
    raise NotImplementedError("T-16")
