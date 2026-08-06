"""Persistence scorer tests -- the four cases that define the project.

Drive the scorer with SYNTHETIC divergence sequences, not real files. It is the
only sane way to test baseline/delta/run-length logic, and it keeps the suite
under 10s. The real files are exercised once, end to end, in
test_acceptance_real_data.py.

The percentages below are the MEASURED ones from VALIDATION_REPORT.md section 6,
not illustrative round numbers.
"""

from __future__ import annotations

import pytest
from tests.conftest import make_window

from copilot.config import Settings
from copilot.detect.persistence import PersistenceScorer
from copilot.models import Anomaly, AnomalyClass, Severity

WINDOW_S = 120.0


def feed(
    scorer: PersistenceScorer, rank: int, series: list[float], start_ts: float = 0.0
) -> list[Anomaly]:
    """Push a per-window divergence series for one worker; collect emissions."""
    out: list[Anomaly] = []
    for i, div in enumerate(series):
        out.extend(scorer.update(start_ts + i * WINDOW_S, {rank: div}, job_id="job_test"))
    return out


@pytest.fixture
def scorer(settings: Settings) -> PersistenceScorer:
    return PersistenceScorer(settings)


class TestPersistenceScorer:
    """The four acceptance cases. If any fails, stop and fix before proceeding."""

    def test_case1_silent_straggler_detected(self, scorer: PersistenceScorer) -> None:
        """job_1 worker 0: baseline +5.6%, rises past +11%, sustained.
        Must emit SILENT with onset at the run's FIRST window."""
        # 5 baseline windows, then the measured run: 11.30, 14.35, 12.25.
        series = [5.64, 6.33, 3.14, 5.52, 8.53, 11.30, 14.35, 12.25]
        emitted = feed(scorer, 0, series)

        assert len(emitted) == 1
        a = emitted[0]
        assert a.anomaly_class == AnomalyClass.SILENT
        assert a.suspect_rank == 0
        assert a.severity == Severity.CRITICAL
        # Baseline is the median of the first five: 5.64.
        assert a.context["baseline_divergence_pct"] == pytest.approx(5.64, abs=0.01)
        # Onset is window index 5 -> t=600, the first window of the run.
        assert a.onset_ts == pytest.approx(600.0)
        # Detected only once the third window CLOSED: 840 + 120 = 960.
        assert a.detected_ts == pytest.approx(960.0)
        assert a.detected_ts - a.onset_ts == pytest.approx(360.0)

    def test_case2_loud_transient_detected(self, scorer: PersistenceScorer) -> None:
        """job_1 worker 6: single samples >1.5x cohort median.
        Must emit LOUD, independent of baseline -- no baseline phase at all."""
        window = make_window(spikes={6: (4, 2.35)}, jitter_pct=0.0)
        medians = {s.ts: 450.0 for s in window.samples}

        emitted = scorer.check_loud(window, medians)

        assert len(emitted) == 1
        a = emitted[0]
        assert a.anomaly_class == AnomalyClass.LOUD
        assert a.suspect_rank == 6
        # Transient, self-resolving, and any static threshold catches it.
        assert a.severity == Severity.WARNING
        assert a.onset_ts == a.detected_ts  # a spike is its own onset

    def test_case3_healthy_transient_ignored(self, scorer: PersistenceScorer) -> None:
        """job_1 worker 1: baseline ~+4.3%, one window at +14.7% (delta +10.4pp,
        which CLEARS the delta gate), then back to baseline.
        Must emit NOTHING -- persistence kills it."""
        series = [4.34, 4.75, 3.14, 2.95, 10.95, 14.70, 3.90, 2.44, 5.04]
        emitted = feed(scorer, 1, series)

        assert emitted == []

    def test_case4_stable_slow_worker_ignored(self, scorer: PersistenceScorer) -> None:
        """job_2 worker 5: ~+8.5% for the ENTIRE run, never changes.
        Must emit NOTHING -- delta ~= 0.

        THIS IS THE TEST THAT V-02 FAILED under the old absolute-level rule.
        It is the reason detect/persistence.py exists in its current form."""
        series = [8.6, 9.11, 8.9, 9.06, 8.29, 9.2, 8.5, 8.8, 9.0, 8.4, 8.7, 9.1]
        emitted = feed(scorer, 5, series)

        assert emitted == []
        # Every post-baseline value clears the 8.0% absolute floor -- a
        # level-based rule WOULD fire here, on the negative control.
        assert all(v > 8.0 for v in series[5:])

    def test_case4_contrast_absolute_rule_would_have_fired(self, settings: Settings) -> None:
        """Pins the actual discrimination, so a regression to level-based
        detection fails loudly rather than quietly."""
        stable_slow = [9.0] * 12  # job_2 w5: always slow, never changes
        degrading = [1.0] * 5 + [11.0] * 7  # job_1 w0: was fine, became slow

        assert feed(PersistenceScorer(settings), 5, stable_slow) == []
        assert len(feed(PersistenceScorer(settings), 0, degrading)) == 1


class TestBaselinePhase:
    def test_emits_nothing_during_baseline(
        self, scorer: PersistenceScorer, settings: Settings
    ) -> None:
        huge = [80.0] * settings.straggler_baseline_windows
        assert feed(scorer, 3, huge) == []

    def test_baseline_uses_median_not_mean(self, scorer: PersistenceScorer) -> None:
        """A transient during the baseline phase must not poison the reference."""
        # Four windows at 2%, one 60% spike. Median = 2.0; mean = 13.6.
        feed(scorer, 4, [2.0, 2.0, 60.0, 2.0, 2.0])

        assert scorer.baselines()[4] == pytest.approx(2.0)

    def test_abstains_if_job_shorter_than_baseline_window(
        self, scorer: PersistenceScorer, settings: Settings
    ) -> None:
        short = [50.0] * (settings.straggler_baseline_windows - 1)
        assert feed(scorer, 2, short) == []
        assert scorer.baselines()[2] is None

    def test_absent_worker_is_skipped_not_reset(self, scorer: PersistenceScorer) -> None:
        """A worker missing from a ragged window has no evidence, which is not
        the same as evidence of recovery."""
        for i, div in enumerate([1.0, 1.0, 1.0, 1.0, 1.0, 9.0, 9.0]):
            scorer.update(i * WINDOW_S, {0: div}, job_id="job_test")
        # Window 7: worker 0 absent entirely.
        scorer.update(7 * WINDOW_S, {}, job_id="job_test")
        emitted = scorer.update(8 * WINDOW_S, {0: 9.0}, job_id="job_test")

        assert len(emitted) == 1  # the run survived the gap


class TestOnsetAndEmission:
    def test_onset_is_first_window_of_run_not_conclusion_window(
        self, scorer: PersistenceScorer
    ) -> None:
        """TTD is measured against onset. Using the conclusion window silently
        flatters our own benchmark by persistence_windows."""
        a = feed(scorer, 0, [1.0] * 5 + [12.0, 12.0, 12.0])[0]

        assert a.onset_ts == pytest.approx(5 * WINDOW_S)  # run start
        assert a.detected_ts > a.onset_ts

    def test_emits_once_per_episode(self, scorer: PersistenceScorer) -> None:
        """Re-emitting every window floods the console and inflates the
        detection count."""
        assert len(feed(scorer, 0, [1.0] * 5 + [12.0] * 15)) == 1

    def test_re_arms_after_recovery(self, scorer: PersistenceScorer) -> None:
        """A worker that recovers and degrades again is a SECOND episode and
        deserves a second page."""
        emitted = feed(scorer, 0, [1.0] * 5 + [12.0] * 4 + [1.0] * 4 + [12.0] * 4)

        assert len(emitted) == 2
        assert emitted[0].onset_ts < emitted[1].onset_ts

    def test_reset_clears_baselines(self, scorer: PersistenceScorer) -> None:
        """Baselines must not carry across runs -- a baseline leaking from job_1
        into job_2 would silently invalidate the negative control."""
        feed(scorer, 0, [9.0] * 6)
        assert scorer.baselines()

        scorer.reset()
        assert scorer.baselines() == {}

    def test_both_gates_required(self, scorer: PersistenceScorer, settings: Settings) -> None:
        """A worker whose baseline was far BELOW the cohort and merely returns to
        parity has a large delta but is recovering, not degrading. The absolute
        floor is what stops it firing."""
        series = [-20.0] * 5 + [2.0] * 6  # delta +22pp, but only 2% divergence
        assert feed(scorer, 9, series) == []
        assert settings.straggler_min_divergence_pct > 2.0


class TestScoring:
    def test_long_moderate_outranks_short_extreme(self, scorer: PersistenceScorer) -> None:
        """score = persistence x magnitude. A magnitude-only score ranks the
        healthy transient above the real straggler -- exactly backwards."""
        long_moderate = scorer.score(delta_pct=5.2, run_length=5)
        short_extreme = scorer.score(delta_pct=8.0, run_length=3)

        assert long_moderate > short_extreme

    def test_score_saturates_at_run_length_times_delta_of_30(
        self, scorer: PersistenceScorer
    ) -> None:
        """KNOWN LIMITATION, pinned so it is a decision rather than a surprise.

        With persistence=3 and delta=5.0, score = run_length * delta_pp / 30,
        so anything past 30 clamps to 1.0 and stops ranking. Measured: job_3
        workers 6 and 7 both score exactly 1.00, and four of job_4's workers do
        too. Ordering within a saturated group is therefore arbitrary.

        It does not affect the four acceptance cases -- job_1 worker 0 scores
        0.66 -- but any future 'top anomaly' UI must not rely on this score to
        break ties between severe anomalies.
        """
        assert scorer.score(delta_pct=10.0, run_length=3) == 1.0
        assert scorer.score(delta_pct=18.4, run_length=3) == 1.0
        assert scorer.score(delta_pct=9.9, run_length=3) < 1.0

    def test_score_is_bounded(self, scorer: PersistenceScorer) -> None:
        assert scorer.score(delta_pct=500.0, run_length=99) == 1.0
        assert scorer.score(delta_pct=0.0, run_length=0) == 0.0

    def test_loud_score_scales_with_ratio(self, scorer: PersistenceScorer) -> None:
        assert scorer.loud_score(2.0) == pytest.approx(0.5)
        assert scorer.loud_score(3.0) == pytest.approx(1.0)
        assert scorer.loud_score(5.0) == 1.0  # clamped
