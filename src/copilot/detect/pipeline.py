"""Wire divergence -> persistence -> ranked anomalies.

The window loop lives here too: turning a flat sample stream into the
NON-OVERLAPPING 120s windows the algorithm is defined on. That windowing is not
an implementation detail -- it is the low-pass filter that makes "sustained"
mean sustained (D-24). Per raw sample, "3 consecutive windows" means 30 seconds,
and a 40-second blip reads as sustained degradation.
"""

from __future__ import annotations

from collections import defaultdict

import numpy as np

from copilot.config import Settings, get_settings
from copilot.detect.divergence import DivergenceDetector, DivergenceResult
from copilot.detect.persistence import PersistenceScorer
from copilot.models import Anomaly, Metric, TelemetrySample, Window


class DetectorPipeline:
    """The Tier A detection path, end to end.

    Deliberately small: one measurement stage, one decision stage. The previous
    multi-detector fan-out existed to cover thermal/collective/ECC signals that
    do not exist in this dataset.
    """

    def __init__(
        self,
        settings: Settings | None = None,
        divergence: DivergenceDetector | None = None,
        scorer: PersistenceScorer | None = None,
    ) -> None:
        """Compose DivergenceDetector + PersistenceScorer. Injectable so tests
        can drive the scorer with synthetic divergence sequences directly --
        which is the only sane way to test persistence logic."""
        self.settings = settings or get_settings()
        self.divergence = divergence or DivergenceDetector(self.settings)
        self.scorer = scorer or PersistenceScorer(self.settings)
        self.last_result: DivergenceResult | None = None

    def window_start(self, ts: float) -> float:
        """Floor a timestamp to its window. Non-overlapping (stride == size), so
        every sample belongs to exactly one window and no sample is counted in
        two cohort medians."""
        size = self.settings.window_size_s
        return float(int(ts // size) * size)

    def evaluate(self, window: Window) -> list[Anomaly]:
        """Measure divergence, feed the scorer, return anomalies sorted by score.

        Expected behaviour on job_1 (this is the acceptance test):
          - worker 0 -> SILENT_STRAGGLER, onset in t in [500, 1100]
          - worker 6 -> loud transient around t ~ 1800-1950
          - worker 1 -> NOTHING, despite its +14.7% peak
          - worker 0 ranked ABOVE worker 1 in every window

        Expected on job_2 (negative control): [] for the entire run.
        """
        result = self.divergence.measure(window)
        self.last_result = result

        anomalies: list[Anomaly] = []

        # LOUD runs even when the silent path abstains: a spike is still a spike
        # in a thin cohort, and it needs no baseline to interpret.
        cohort_median_by_ts = self._per_timestamp_medians(window)
        if cohort_median_by_ts:
            anomalies.extend(self.scorer.check_loud(window, cohort_median_by_ts))

        if not result.abstained:
            anomalies.extend(
                self.scorer.update(
                    result.window_ts,
                    result.divergence_pct,
                    job_id=window.job_id,
                    cohort_median=result.cohort_median,
                )
            )

        return sorted(anomalies, key=lambda a: a.score, reverse=True)

    def run(self, samples: list[TelemetrySample]) -> list[Anomaly]:
        """Window a whole sample stream and evaluate each window in order.

        Windows are evaluated in ascending time and none are skipped: the
        persistence run-length counter only means anything if windows arrive in
        sequence.
        """
        if not samples:
            return []

        job_id = samples[0].job_id
        buckets: dict[float, list[TelemetrySample]] = defaultdict(list)
        for s in samples:
            buckets[self.window_start(s.ts)].append(s)

        size = self.settings.window_size_s
        out: list[Anomaly] = []
        for start in sorted(buckets):
            out.extend(
                self.evaluate(
                    Window(
                        start_ts=start,
                        end_ts=start + size,
                        job_id=job_id,
                        samples=buckets[start],
                    )
                )
            )
        return out

    def _per_timestamp_medians(self, window: Window) -> dict[float, float]:
        """Cohort median at each RAW timestamp inside the window.

        The LOUD path needs per-sample resolution; the SILENT path must not have
        it. Same window, two granularities, deliberately.
        """
        by_ts: dict[float, list[float]] = defaultdict(list)
        for s in window.by_metric(Metric.ITERATION_TIME_NORM):
            if s.rank is not None:
                by_ts[s.ts].append(s.value)
        min_ranks = self.settings.min_ranks_for_cohort
        return {ts: float(np.median(v)) for ts, v in by_ts.items() if len(v) >= min_ranks}

    def reset(self) -> None:
        self.scorer.reset()
        self.last_result = None
