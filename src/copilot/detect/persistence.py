"""Baseline-relative persistence scoring — the decision layer.

CORRECTED after V-02 failed. See docs/VALIDATION_REPORT.md sections 3-4.

Two measured facts drive this module's entire design:

  job_1 worker 1 : +8.0% baseline -> +14.7% for ONE window, healthy transient
  job_2 worker 5 : +9.1% at t=1  -> +8.3% at t=1801, ALWAYS slow, healthy
  job_1 worker 0 : +1.5% baseline -> +10.5% sustained, THE REAL STRAGGLER

Note what this rules out:
  - Magnitude alone  -> ranks worker 1 first.            Wrong.
  - Absolute level   -> flags worker 5 on the CONTROL job. Wrong.
  - Level + persistence -> still flags worker 5.          Wrong.

Only DELTA-FROM-OWN-BASELINE + PERSISTENCE resolves all three:

    baseline_i = median divergence of worker i over the first
                 `straggler_baseline_windows` windows
    delta_i(t) = divergence_i(t) - baseline_i
    SILENT     = delta_i > straggler_delta_pct
                 for >= straggler_persistence_windows CONSECUTIVE windows

The story this gives us is also the right one operationally:
"We don't page you about the worker that has always been slow.
 We page you about the one that changed."

TODO T-12: implement.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from copilot.config import Settings, get_settings
from copilot.detect.base import make_anomaly_id
from copilot.models import Anomaly, AnomalyClass, Metric, Severity, Window

NAME = "persistence"


@dataclass
class WorkerState:
    """Per-worker detection state. Reset between runs -- baselines never carry."""

    baseline_samples: list[float] = field(default_factory=list)
    baseline: float | None = None
    run_length: int = 0
    #: HIGH-WATER MARK of run_length, which resets to 0 on any failed window.
    #:
    #: Exists for the console. BaselinePanel showed delta alone, and on job_1
    #: that argues AGAINST the detection: rank 1's delta is LARGER than rank 0's
    #: and rank 1 was correctly not flagged. MEASURED, at D-04 -- at the very
    #: window where rank 0 fired (t=840-960) rank 1 sat at +6.98pp against rank
    #: 0's +6.61pp, and over the whole run rank 1 peaked at +12.80pp against
    #: +8.71pp. Its longest run reached 2 of the 3 required.
    #:
    #: (An earlier version of this comment quoted "+5.0pp vs +4.4pp". Those were
    #: read off the live console at one instant -- the panel computes delta
    #: against the latest sample -- and are not reproducible from a run. The
    #: window-level and peak figures above make the same point and can be
    #: re-derived from the trace.)
    #:
    #: Without the run length on screen, the discrimination looks arbitrary or
    #: simply wrong.
    #:
    #: The high-water mark rather than the live counter: by the end of a run the
    #: live value is usually 0 for everyone, which explains nothing.
    longest_run: int = 0
    run_start_ts: float | None = None
    emitted: bool = False


class PersistenceScorer:
    """Aggregates per-window divergence into classified anomalies."""

    name = NAME

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._state: dict[int, WorkerState] = {}
        self._loud_emitted: set[int] = set()

    def _worker(self, rank: int) -> WorkerState:
        if rank not in self._state:
            self._state[rank] = WorkerState()
        return self._state[rank]

    def baselines(self) -> dict[int, float | None]:
        """Established baseline per worker. Feeds the console's BaselinePanel,
        which is on the never-cut list: without it, the reason we stay silent on
        the always-slow worker is invisible and has to be explained in words."""
        return {rank: st.baseline for rank, st in sorted(self._state.items())}

    def longest_runs(self) -> dict[int, int]:
        """Longest consecutive run over BOTH gates, per worker.

        The other half of D-22. Delta says a worker changed; this says whether
        it stayed changed, and it is the half that explains every non-detection
        the console displays.
        """
        return {rank: st.longest_run for rank, st in sorted(self._state.items())}

    def update(
        self,
        window_ts: float,
        divergences: dict[int, float],
        *,
        job_id: str = "unknown",
        cohort_median: float | None = None,
    ) -> list[Anomaly]:
        """Feed one window's divergences; emit anomalies that now qualify.

        Takes a plain {rank: divergence_pct} dict rather than a Window so that
        tests can drive it with synthetic sequences -- the only sane way to test
        baseline/delta/run-length logic (M-07).

        A worker absent from `divergences` (dropped as flat, or simply not
        present in a ragged window) is SKIPPED, not reset. Absence is missing
        evidence, not evidence of recovery.

        PHASE 1 -- BASELINE (first `straggler_baseline_windows` windows)
          Collect divergences. Emit nothing. At the end of the phase, set
          baseline_i = median(collected). Median, not mean -- a transient during
          the baseline phase would otherwise poison the reference.

        PHASE 2 -- DETECTION
          For each worker:
            delta = divergence - baseline
            if delta > straggler_delta_pct AND divergence > straggler_min_divergence_pct:
                run_length += 1
                if run_length == 1: run_start_ts = window_ts
                if run_length >= straggler_persistence_windows and not emitted:
                    emit SILENT_STRAGGLER, onset_ts = run_start_ts, emitted = True
            else:
                run_length = 0; run_start_ts = None; emitted = False

        LOUD TRANSIENT (independent of the above)
          Any single sample > loud_transient_multiplier x cohort median.
          Emit as AnomalyClass.LOUD immediately. Baseline-independent by design:
          a 2x spike is an event regardless of history.

        CRITICAL DETAILS
          - onset_ts is the FIRST window of the run, not the window where we
            concluded. Time-to-detect is measured against onset, so using the
            conclusion window silently flatters our own benchmark.
          - `emitted` prevents re-emitting every window of a long episode, which
            would flood the console and inflate the detection count.
          - Skip workers whose window variance < min_variance_for_window
            (job_2 worker 0's constant-710 tail).
          - Both gates are required: delta catches stable-slow workers, the
            absolute floor catches the case where a worker's baseline was
            negative and it merely returns to parity.

        ACCEPTANCE (these are the tests, T-14):
          job_1 w0 -> SILENT, onset in t in [500, 1100]
          job_1 w6 -> LOUD around t ~ 1800-1950
          job_1 w1 -> NOTHING (delta clears, persistence does not)
          job_2 w5 -> NOTHING (delta ~ -0.8pp, never clears)
          job_2    -> ZERO anomalies for the entire run
        """
        s = self.settings
        out: list[Anomaly] = []

        for rank, divergence in sorted(divergences.items()):
            st = self._worker(rank)

            # ---- PHASE 1: baseline. Collect, emit nothing. -------------------
            if st.baseline is None:
                st.baseline_samples.append(divergence)
                if len(st.baseline_samples) >= s.straggler_baseline_windows:
                    # MEDIAN, not mean: a transient landing inside the baseline
                    # phase would otherwise drag the reference up and immunise
                    # the worker against ever being detected.
                    st.baseline = float(np.median(st.baseline_samples))
                continue

            # ---- PHASE 2: detection ------------------------------------------
            delta = divergence - st.baseline

            # BOTH gates are required and they catch different things.
            #   delta  -- the primary rule (D-22). job_2 worker 5 sits at +8-9%
            #             for the whole run; on level alone it is flagged on the
            #             NEGATIVE CONTROL. Level does not separate; change does.
            #   floor  -- sanity gate. Stops a worker whose baseline was well
            #             below the cohort from firing merely by returning to
            #             parity, which is a recovery, not a degradation.
            if delta > s.straggler_delta_pct and divergence > s.straggler_min_divergence_pct:
                st.run_length += 1
                st.longest_run = max(st.longest_run, st.run_length)
                if st.run_length == 1:
                    st.run_start_ts = window_ts

                if st.run_length >= s.straggler_persistence_windows and not st.emitted:
                    st.emitted = True
                    out.append(
                        self._silent_anomaly(
                            rank=rank,
                            job_id=job_id,
                            window_ts=window_ts,
                            divergence=divergence,
                            delta=delta,
                            baseline=st.baseline,
                            run_length=st.run_length,
                            cohort_median=cohort_median,
                        )
                    )
            else:
                st.run_length = 0
                st.run_start_ts = None
                # Re-arm: a worker that recovers and degrades again is a second
                # episode and deserves a second page.
                st.emitted = False

        return out

    def check_loud(self, window: Window, cohort_median_by_ts: dict[float, float]) -> list[Anomaly]:
        """LOUD transients, independent of baseline and of persistence.

        RAW SAMPLES against the PER-TIMESTAMP cohort median -- deliberately the
        opposite choice from the silent path. The 120s window median is the
        low-pass filter that makes "sustained" mean sustained; applied here it
        would erase the very spike we are looking for. job_1 worker 6 fires on
        6 samples spanning ~70s.

        Baseline-independent by design: a 2x spike is an event regardless of
        where the worker normally sits.
        """
        s = self.settings
        out: list[Anomaly] = []
        # rank -> (first_ts, peak_ratio, peak_value, peak_ts, n_samples)
        seen: dict[int, tuple[float, float, float, float, int]] = {}

        for sample in sorted(window.by_metric(Metric.ITERATION_TIME_NORM), key=lambda x: x.ts):
            if sample.rank is None:
                continue
            median = cohort_median_by_ts.get(sample.ts)
            if not median or median <= 0.0:
                continue
            ratio = sample.value / median
            if ratio <= s.loud_transient_multiplier:
                continue
            prev = seen.get(sample.rank)
            if prev is None:
                seen[sample.rank] = (sample.ts, ratio, sample.value, sample.ts, 1)
            else:
                first_ts, peak_ratio, peak_value, peak_ts, n = prev
                if ratio > peak_ratio:
                    peak_ratio, peak_value, peak_ts = ratio, sample.value, sample.ts
                seen[sample.rank] = (first_ts, peak_ratio, peak_value, peak_ts, n + 1)

        for rank, (first_ts, ratio, value, peak_ts, n) in sorted(seen.items()):
            if rank in self._loud_emitted:
                continue
            self._loud_emitted.add(rank)
            out.append(
                Anomaly(
                    anomaly_id=make_anomaly_id(NAME, window.job_id, first_ts, f"rank{rank}"),
                    # Both are the FIRST exceeding sample, not the peak. We would
                    # have fired on the first one; dating the anomaly from the
                    # peak instead would move onset later and shrink our own
                    # measured time-to-detect for free.
                    detected_ts=first_ts,
                    # A spike IS its own onset -- there is no run to trace back
                    # to, so time-to-detect is honestly ~0 for this class. We
                    # concede this class to threshold alerting on stage.
                    onset_ts=first_ts,
                    detector=NAME,
                    anomaly_class=AnomalyClass.LOUD,
                    job_id=window.job_id,
                    suspect_rank=rank,
                    metric=Metric.ITERATION_TIME_NORM,
                    score=self.loud_score(ratio),
                    # WARNING, not CRITICAL: a transient self-resolves, and any
                    # static threshold already catches it. The sustained silent
                    # straggler is the one burning money continuously.
                    severity=Severity.WARNING,
                    summary=(
                        f"LOUD transient: rank {rank} peaked at {value:.0f} "
                        f"({ratio:.2f}x the cohort median) at t={peak_ts:.0f}s, "
                        f"first exceeded at t={first_ts:.0f}s"
                    ),
                    context={
                        "peak_ratio_to_cohort_median": round(ratio, 3),
                        "peak_value": value,
                        "peak_ts": peak_ts,
                        "samples_over_threshold": n,
                        "multiplier_threshold": s.loud_transient_multiplier,
                    },
                )
            )
        return out

    def _silent_anomaly(
        self,
        *,
        rank: int,
        job_id: str,
        window_ts: float,
        divergence: float,
        delta: float,
        baseline: float,
        run_length: int,
        cohort_median: float | None,
    ) -> Anomaly:
        st = self._state[rank]
        # onset is the FIRST window of the run, NOT this concluding window.
        # Time-to-detect is measured from onset, so using the conclusion window
        # would silently flatter our own benchmark by persistence_windows.
        onset = st.run_start_ts if st.run_start_ts is not None else window_ts
        # We could not have known until the concluding window CLOSED. window_ts
        # is its start, so detecting "at" window_ts would credit us with a
        # full window we had not yet observed -- one whole window of free
        # time-to-detect, every time. TTD for job_1 w0 is 360s, not 240s.
        detected = window_ts + self.settings.window_size_s
        return Anomaly(
            anomaly_id=make_anomaly_id(NAME, job_id, onset, f"rank{rank}"),
            detected_ts=detected,
            onset_ts=onset,
            detector=NAME,
            anomaly_class=AnomalyClass.SILENT,
            job_id=job_id,
            suspect_rank=rank,
            metric=Metric.ITERATION_TIME_NORM,
            score=self.score(delta, run_length),
            # CRITICAL: sustained, invisible to threshold alerting, and burning
            # money for every window it continues.
            severity=Severity.CRITICAL,
            summary=(
                f"SILENT straggler: rank {rank} is {divergence:.1f}% above the cohort "
                f"median, {delta:+.1f}pp above its own baseline of {baseline:.1f}%, "
                f"sustained {run_length} consecutive windows"
            ),
            context={
                "divergence_pct": round(divergence, 3),
                "baseline_divergence_pct": round(baseline, 3),
                "delta_pp": round(delta, 3),
                "run_length_windows": run_length,
                "cohort_median": cohort_median,
                "delta_threshold_pp": self.settings.straggler_delta_pct,
                "persistence_windows": self.settings.straggler_persistence_windows,
            },
        )

    def score(self, delta_pct: float, run_length: int) -> float:
        """Normalized 0-1. Weight persistence and delta JOINTLY so a long
        moderate change outranks a short extreme one.

            score = min(1.0, (run_length / persistence_windows)
                             * (delta_pct / delta_threshold) / 2)

        The joint product is the point (D-20). A magnitude-only score ranks
        job_1 worker 1's single +14.7% window above worker 0's sustained
        degradation -- exactly backwards, and measured.
        """
        s = self.settings
        if s.straggler_persistence_windows <= 0 or s.straggler_delta_pct <= 0:
            return 0.0
        raw = (
            (run_length / s.straggler_persistence_windows)
            * (delta_pct / s.straggler_delta_pct)
            / 2.0
        )
        return float(min(1.0, max(0.0, raw)))

    def loud_score(self, ratio: float) -> float:
        """Normalized 0-1 for a transient. Scales with how far past the cohort
        median the spike went: 1.5x -> 0.25, 2x -> 0.5, 3x -> 1.0."""
        return float(min(1.0, max(0.0, (ratio - 1.0) / 2.0)))

    def reset(self) -> None:
        """Clear all state between scenario runs. Baselines do NOT carry over --
        a baseline leaking from job_1 into job_2 would silently invalidate the
        negative control, which is the result the whole project rests on."""
        self._state.clear()
        self._loud_emitted.clear()
