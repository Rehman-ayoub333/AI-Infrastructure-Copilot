"""Cost model tests. Pure function, table-driven.

This is the number on stage. It must be right, and the edge cases must not produce
anything embarrassing.

TODO T-17: implement.
"""

from __future__ import annotations

import pytest


class TestCostModel:
    def test_zero_degradation_is_zero_cost(self) -> None:
        pytest.skip("T-17")

    def test_total_stall_caps_at_full_burn(self) -> None:
        """degradation_factor must clamp to 1.0. A '>100% degraded' figure on a
        projector is a credibility loss you cannot recover from."""
        pytest.skip("T-17")

    def test_burn_rate_scales_with_gpu_count(self) -> None:
        """The whole job is impaired, not just the bad GPU -- that's the synchronous
        collective argument and it's what makes the number large. Assert it."""
        pytest.skip("T-17")

    def test_projected_waste_sets_estimated_flag(self) -> None:
        """Anything derived from the assumed checkpoint interval MUST set
        estimated=True."""
        pytest.skip("T-17")

    def test_missing_onset_falls_back_and_flags_estimated(self) -> None:
        pytest.skip("T-17")
