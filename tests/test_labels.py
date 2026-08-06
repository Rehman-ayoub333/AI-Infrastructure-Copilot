"""Label derivation tests — T-12.

TODO T-12: implement.
"""

from __future__ import annotations

import pytest


class TestLabelDerivation:
    def test_every_label_marked_derived(self) -> None:
        """derived=True and derivation_method populated, always. No
        hand-annotated labels exist in this dataset, and presenting derived
        ones as annotated is the fastest way to lose a room that knows it."""
        pytest.skip("T-12")

    def test_job_2_derives_zero_labels(self) -> None:
        """The negative control. If this fails, the detector is miscalibrated
        and every downstream number is suspect."""
        pytest.skip("T-12")

    def test_job_1_derives_silent_and_loud(self) -> None:
        """Worker 0 SILENT, worker 6 LOUD, in the same job."""
        pytest.skip("T-12")

    def test_onset_precedes_detection(self) -> None:
        """onset_ts must be the first window of the sustained run. TTD is
        measured against it; a late onset flatters our own benchmark."""
        pytest.skip("T-12")

    def test_disagreements_are_logged_not_dropped(self) -> None:
        """agrees_with_published=False must be recorded and surfaced in the
        cross-check report, never silently discarded."""
        pytest.skip("T-12")

    def test_cross_check_uses_published_independently(self) -> None:
        """PUBLISHED must not feed derivation -- only verify it. The
        independence is what makes the cross-check meaningful evidence against
        the circularity objection (BENCHMARK_DESIGN.md section 4)."""
        pytest.skip("T-12")
