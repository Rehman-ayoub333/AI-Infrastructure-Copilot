"""Cross-worker divergence — the measurement layer.

Replaces straggler.py. Computes HOW FAR each worker is from its cohort right now.
It does NOT decide whether that constitutes a straggler -- persistence.py does
that, because magnitude alone gets the answer wrong (see D-20).

HARD RULE: no LLM calls in this package. Detection runs on every window,
continuously, and cross-rank statistics is a job statistics does better than a
language model.

MEASURED CALIBRATION (docs/VALIDATION.md section 4, job_1_norm.csv):
  - healthy workers deviate +/-3-8% from the cohort median
  - the cohort median itself DRIFTS: 471 -> 418 over the run. This is why an
    absolute threshold cannot work and a relative one can.
  - worker 1 hits +14.7% at t=501 while perfectly healthy (single window)
  - worker 0 sits at ~+10% from t~1000 onward (real degradation)

TODO T-11: implement.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from copilot.config import Settings, get_settings
from copilot.models import Metric, Window

NAME = "divergence"


@dataclass
class DivergenceResult:
    """One window's measurements. Empty when the detector abstains.

    `abstained` + `reason` exist because "no divergence" and "could not measure"
    are different facts, and a run that silently abstains on half its windows
    while reporting zero anomalies looks identical to a clean run.
    """

    window_ts: float
    divergence_pct: dict[int, float] = field(default_factory=dict)
    modified_z: dict[int, float] = field(default_factory=dict)
    rank_medians: dict[int, float] = field(default_factory=dict)
    cohort_median: float | None = None
    cohort_mad: float | None = None
    n_ranks: int = 0
    abstained: bool = False
    reason: str | None = None

    def __bool__(self) -> bool:
        return not self.abstained


class DivergenceDetector:
    """Per-window, per-worker divergence from the cohort median."""

    name = NAME

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def measure(self, window: Window) -> DivergenceResult:
        """Full measurement for one window. `evaluate` is the thin dict view.

        Steps are numbered to match M-05.
        """
        s = self.settings
        result = DivergenceResult(window_ts=window.start_ts)

        # 1. Group ITERATION_TIME_NORM by rank; per-rank median in this window.
        by_rank: dict[int, list[float]] = {}
        for sample in window.by_metric(Metric.ITERATION_TIME_NORM):
            if sample.rank is None:
                continue
            by_rank.setdefault(sample.rank, []).append(sample.value)

        if not by_rank:
            result.abstained = True
            result.reason = "no ITERATION_TIME_NORM samples in window"
            return result

        # 2. Drop ranks with effectively zero in-window variance.
        #    MEASURED (D-23): job_2 has 10 such cells -- a held value repeated,
        #    which is padding, not telemetry. Constant series drag MAD toward
        #    zero and manufacture enormous z-scores out of nothing.
        rank_medians: dict[int, float] = {}
        dropped_flat: list[int] = []
        for rank, values in by_rank.items():
            arr = np.asarray(values, dtype=float)
            if float(np.var(arr)) < s.min_variance_for_window:
                dropped_flat.append(rank)
                continue
            rank_medians[rank] = float(np.median(arr))

        # 3. RECOUNT the ranks present in THIS window. Never assume a fixed
        #    cohort: job_2's tail thins to a single worker (D-23), and a
        #    cross-rank median over 1-3 workers is not a measurement.
        if len(rank_medians) < s.min_ranks_for_cohort:
            result.abstained = True
            result.n_ranks = len(rank_medians)
            result.reason = (
                f"cohort of {len(rank_medians)} < min_ranks_for_cohort "
                f"({s.min_ranks_for_cohort})"
                + (f"; dropped flat ranks {sorted(dropped_flat)}" if dropped_flat else "")
            )
            return result

        # 4. Cohort median and MAD -- MEDIAN AND MAD, NEVER MEAN AND STDEV.
        #    With one bad worker in ten, mean and stdev are both dragged by the
        #    very outlier being measured, understating it. Mean-based here is a
        #    BUG, not a variant.
        medians = np.asarray(list(rank_medians.values()), dtype=float)
        cohort_median = float(np.median(medians))
        cohort_mad = float(np.median(np.abs(medians - cohort_median)))

        if cohort_median == 0.0:
            result.abstained = True
            result.reason = "cohort median is zero; divergence undefined"
            return result

        # 5. Divergence as a percentage of the CURRENT cohort median. Recomputed
        #    every window on purpose: the cohort drifts (461 -> 451 across
        #    job_1) and a worker that fails to drift with it is anomalous even
        #    though its absolute value never looks unusual.
        result.divergence_pct = {
            rank: (median - cohort_median) / cohort_median * 100.0
            for rank, median in rank_medians.items()
        }

        # 6. Iglewicz-Hoaglin modified z. Guard MAD == 0 (uniform cohort)
        #    rather than dividing -- z is left empty, divergence still stands.
        if cohort_mad > 0.0:
            result.modified_z = {
                rank: 0.6745 * (median - cohort_median) / cohort_mad
                for rank, median in rank_medians.items()
            }

        result.rank_medians = rank_medians
        result.cohort_median = cohort_median
        result.cohort_mad = cohort_mad
        result.n_ranks = len(rank_medians)
        return result

    def evaluate(self, window: Window) -> dict[int, float]:
        """Return {rank: divergence_pct} for this window.

        Returns raw measurements, NOT anomalies. persistence.py aggregates
        these across windows and decides what is real.

        Algorithm:
          1. Group ITERATION_TIME_NORM samples by rank; take each rank's median
             within the window.
          2. Drop ranks whose in-window variance < min_variance_for_window.
             MEASURED: job_2 worker 0's tail is a constant 710 -- padding, not
             telemetry, and it drags MAD toward zero.
          3. COUNT THE RANKS PRESENT IN THIS WINDOW. If fewer than
             `min_ranks_for_cohort` -> return {}.
             MEASURED: job_2 is RAGGED -- only worker 0 continues past t~2400.
             Do NOT assume a fixed cohort size for the whole job; recount every
             window. See VALIDATION_REPORT.md section 5.
          4. cohort_median = median(rank_medians)
             mad = median(|rank_median - cohort_median|)
          5. divergence_pct = (rank_median - cohort_median) / cohort_median * 100
          6. Guard mad == 0 (uniform cohort) -> return {} rather than dividing.

        Step 4 recomputes the cohort median EVERY window. That is the trick: the
        cohort drifts (471 -> 418 across job_1) and a worker that fails to drift
        with it is anomalous even though its absolute value never looks unusual.

        This module returns MEASUREMENTS ONLY. It does not know what a straggler
        is -- persistence.py compares these against each worker's own baseline,
        because level alone flags the stably-slow worker on the control job.
        """
        return self.measure(window).divergence_pct

    def modified_z(self, window: Window) -> dict[int, float]:
        """Iglewicz-Hoaglin modified z-score: 0.6745 * (x - median) / MAD.

        0.6745 makes MAD a consistent estimator of sigma for normal data.
        Median/MAD, never mean/stdev -- a mean-based implementation is a BUG,
        not a variant, because the outlier drags the statistic it is measured
        against.
        """
        return self.measure(window).modified_z
