"""Label derivation tests — T-12.

THESE SIX TESTS SPENT THE WHOLE PROJECT AS `pytest.skip("T-12")`. T-12 shipped
in Phase 2 and they were never unskipped, so the properties they name -- every
label marked derived, the negative control deriving nothing, onset preceding
detection -- had no test behind them while the benchmark was built on top.

A skipped test is a TODO wearing the costume of coverage. See
test_suite_hygiene.py, which now fails the gate on unconditional skips.
"""

from __future__ import annotations

import pytest

from copilot.bench.labels import (
    PUBLISHED,
    cross_check_report,
    derivation_method,
    derive_all,
    derive_labels,
)
from copilot.config import get_settings
from copilot.models import AnomalyClass

SETTINGS = get_settings()

pytestmark = pytest.mark.skipif(
    not (SETTINGS.minibatch_dir / "job_1_norm.csv").exists(),
    reason="cluster trace not present at COPILOT_CLUSTERDATA_DIR",
)


@pytest.fixture(scope="module")
def all_labels():
    return derive_all()


class TestLabelDerivation:
    def test_every_label_marked_derived(self, all_labels) -> None:
        """derived=True and derivation_method populated, always. No
        hand-annotated labels exist in this dataset, and presenting derived
        ones as annotated is the fastest way to lose a room that knows it."""
        assert all_labels, "no labels derived at all -- the rest asserts nothing"
        for label in all_labels:
            assert label.derived is True
            assert label.derivation_method

    def test_derivation_method_is_built_from_config(self, all_labels) -> None:
        """A hardcoded copy of the thresholds is how the Phase 0 gate came to
        claim a 10-window baseline while the detector used 5 (D-24)."""
        method = derivation_method(SETTINGS)

        assert all_labels
        assert f"{SETTINGS.straggler_delta_pct}pp" in method
        assert f"{SETTINGS.straggler_baseline_windows} windows" in method
        assert all(label.derivation_method == method for label in all_labels)

    def test_job_2_derives_zero_labels(self) -> None:
        """The negative control. If this fails, the detector is miscalibrated
        and every downstream number is suspect."""
        assert derive_labels("job_2") == []

    def test_job_1_derives_silent_and_loud(self) -> None:
        """Worker 0 SILENT, worker 6 LOUD, in the same job."""
        labels = derive_labels("job_1")
        by_class = {label.anomaly_class: label for label in labels}

        assert AnomalyClass.SILENT in by_class
        assert AnomalyClass.LOUD in by_class
        assert by_class[AnomalyClass.SILENT].culprit_rank == 0
        assert by_class[AnomalyClass.LOUD].culprit_rank == 6

    def test_onset_precedes_detection(self, all_labels) -> None:
        """onset_ts must be the first window of the sustained run. TTD is
        measured against it; a late onset flatters our own benchmark.

        The equality case is real and allowed: a LOUD transient's onset IS its
        first exceeding sample, so onset == detection for that class."""
        assert all_labels
        for label in all_labels:
            assert label.onset_ts <= label.detect_deadline_ts, (
                f"{label.incident_id}: onset {label.onset_ts} after "
                f"detection deadline {label.detect_deadline_ts}"
            )

    def test_disagreements_are_logged_not_dropped(self, all_labels) -> None:
        """agrees_with_published=False must be recorded and surfaced in the
        cross-check report, never silently discarded."""
        report = cross_check_report(all_labels)

        assert "disagreements" in report
        assert isinstance(report["disagreements"], list)
        # Every job in PUBLISHED must appear, agreeing or not. A report that
        # only lists agreements is a report that cannot embarrass us.
        assert set(report["per_job"]) == set(PUBLISHED)

    def test_cross_check_uses_published_independently(self, all_labels) -> None:
        """PUBLISHED must not feed derivation -- only verify it. The
        independence is what makes the cross-check meaningful evidence against
        the circularity objection (BENCHMARK_DESIGN.md section 4).

        Asserted structurally: mutating PUBLISHED must not change a single
        derived label. If derivation ever consulted it, this fails.
        """
        original = dict(PUBLISHED["job_2"])
        try:
            PUBLISHED["job_2"] = {"has_straggler": True, "note": "corrupted for the test"}
            assert derive_labels("job_2") == [], (
                "derivation changed when PUBLISHED changed -- the cross-check is circular"
            )
        finally:
            PUBLISHED["job_2"] = original

    def test_cross_check_reports_agreement_on_all_four_jobs(self, all_labels) -> None:
        """The measured result: README agrees 4/4. This is the number on the
        credibility slide, so it gets a test rather than a memory."""
        report = cross_check_report(all_labels)

        assert report["jobs_in_agreement"] == 4
        assert report["disagreements"] == []
