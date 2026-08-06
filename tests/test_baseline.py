"""Baseline fairness tests.

FT-15. These tests exist to protect the benchmark's credibility, not the
baseline's feelings. If the baseline is crippled, our numbers mean nothing --
and this audience has personally configured exactly this alerting.

TODO T-36: implement.
"""

from __future__ import annotations

import pytest


class TestThresholdBaseline:
    def test_detects_obvious_thermal_fault(self) -> None:
        """The baseline MUST catch the easy cases. If it doesn't, we crippled it
        and every comparison downstream is worthless."""
        pytest.skip("T-36")

    def test_detects_ecc_storm(self) -> None:
        pytest.skip("T-36")

    def test_structurally_misses_silent_straggler(self) -> None:
        """The load-bearing result: with fair thresholds and a generous deadline,
        a 4% divergence never crosses an absolute threshold. Demonstrate it --
        do not simulate it, and do not assert it in a slide without this test
        behind it."""
        pytest.skip("T-36")

    def test_thresholds_are_config_driven(self) -> None:
        """No hardcoded thresholds. They must be visible and defensible in
        config.py, because someone will ask what they were."""
        pytest.skip("T-36")

    def test_false_positive_rate_on_healthy_is_measured(self) -> None:
        """We report the baseline's false positives too. Reporting only our own
        would be the same dishonesty we're accusing threshold alerting of."""
        pytest.skip("T-36")
