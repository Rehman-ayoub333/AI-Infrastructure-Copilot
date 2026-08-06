"""Benchmark harness tests.

FT-16. The harness is the credibility artifact; these tests make sure it is
measuring what it claims to measure.

TODO T-37: implement.
"""

from __future__ import annotations

import pytest


class TestBenchmarkHarness:
    def test_time_to_detect_is_measured_from_onset(self) -> None:
        """NOT from detection start, NOT from scenario start. Onset. This is the
        difference between a benchmark and a claim."""
        pytest.skip("T-37")

    def test_deadline_applies_symmetrically(self) -> None:
        """Late detection is a miss for BOTH systems. Applying the deadline to
        only one is the most common way benchmarks get quietly rigged."""
        pytest.skip("T-37")

    def test_healthy_scenario_counts_false_positives(self) -> None:
        """Detection rate without false-positive rate is a half-truth, and it is
        the half a judge will ask about."""
        pytest.skip("T-37")

    def test_baseline_fault_class_is_marked_na_not_zero(self) -> None:
        """The baseline structurally cannot classify. Reporting 0% implies it
        tried and failed; N/A is accurate and is also a better line in the
        pitch."""
        pytest.skip("T-37")

    def test_report_conforms_to_model(self) -> None:
        pytest.skip("T-37")
