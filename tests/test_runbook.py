"""Runbook generation tests.

FT-12 in docs/FEATURES.md. Snapshot per fault class.

TODO T-24: implement.
"""

from __future__ import annotations

import pytest


class TestRunbook:
    def test_every_command_contains_the_culprit_id(self) -> None:
        """A command that doesn't name the actual device is a generic suggestion,
        and a judge will read it as the system not really knowing."""
        pytest.skip("T-24")

    def test_no_step_is_generic(self) -> None:
        """Assert no action matches /investigate|check the|look into/i.
        Blunt, but it catches the exact failure that undermines the whole
        'we tell you what to type' claim."""
        pytest.skip("T-24")

    def test_automatable_only_on_low_risk(self) -> None:
        """Contract invariant. MEDIUM or HIGH + automatable is a bug, not a
        judgement call."""
        pytest.skip("T-24")

    def test_low_confidence_leads_with_verification(self) -> None:
        """Below 0.5 confidence, step 1 must verify rather than act. Acting on a
        coin flip is how tools permanently lose an operator's trust."""
        pytest.skip("T-24")

    def test_each_fault_class_produces_distinct_runbook(self) -> None:
        pytest.skip("T-24")
