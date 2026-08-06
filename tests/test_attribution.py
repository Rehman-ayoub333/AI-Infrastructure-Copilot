"""Substrate B attribution tests — M-08.

TODO T-21: implement. Marked `integration` — needs Parquet fixtures.
"""

from __future__ import annotations

import pytest


@pytest.mark.integration
class TestAttributionBuilder:
    def test_zero_orphan_joins(self) -> None:
        """A silent orphan drop biases every co-location statistic downstream."""
        pytest.skip("T-21")

    def test_never_joins_on_inst_id(self) -> None:
        """inst_id is a JOB id, not an instance id. Joining on it fans out.
        Assert the join key is worker_name."""
        pytest.skip("T-21")

    def test_filters_cpu_only_machines(self) -> None:
        """pai_machine_spec contains rows with gpu_type='CPU', cap_gpu=0."""
        pytest.skip("T-21")

    def test_filters_zero_gpu_util(self) -> None:
        """gpu_wrk_util=0 is common and poisons cohort medians."""
        pytest.skip("T-21")

    def test_filters_to_worker_tasks(self) -> None:
        """A parameter server and a worker are not comparable; mixing them
        manufactures fake stragglers."""
        pytest.skip("T-21")

    def test_colocated_peers_require_lifetime_overlap(self) -> None:
        pytest.skip("T-21")

    def test_gpu_sharing_requires_same_machine_and_gpu_name(self) -> None:
        pytest.skip("T-21")

    def test_provenance_always_set(self) -> None:
        """AttributionContext.provenance must never be empty. The console
        renders a chip from it and the agent prompt keys off it. Removing it
        enables the cross-substrate overclaim (RISK_ANALYSIS.md R-05)."""
        pytest.skip("T-21")
