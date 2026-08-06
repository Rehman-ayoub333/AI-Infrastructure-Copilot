"""Diagnosis agent tests. Mocked LLM -- no network in test-fast.

TODO T-22: implement.
"""

from __future__ import annotations

import pytest


class TestDiagnosisAgent:
    def test_makes_at_least_two_tool_calls(self, mock_llm) -> None:
        """A diagnosis with an empty evidence chain has no demo value and no
        credibility. The loop must gather evidence before concluding."""
        pytest.skip("T-22")

    def test_populates_evidence_chain(self, mock_llm) -> None:
        """Every tool call and its finding must land in Diagnosis.evidence -- the
        console renders it live."""
        pytest.skip("T-22")

    def test_falls_back_when_api_unavailable(self, monkeypatch) -> None:
        """Pull the API key, assert we still get a Diagnosis with
        used_fallback=True. This test IS the offline guarantee."""
        pytest.skip("T-22")

    def test_respects_max_tool_calls(self, mock_llm) -> None:
        """An unbounded loop will hang the demo."""
        pytest.skip("T-22")

    def test_confidence_is_in_range(self, mock_llm) -> None:
        pytest.skip("T-22")


@pytest.mark.llm
class TestDiagnosisAgentLive:
    """Real API calls. Excluded from test-fast; run before the demo."""

    def test_end_to_end_on_straggler_scenario(self) -> None:
        pytest.skip("T-22")
