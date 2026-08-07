"""Substrate B attribution tests — M-08.

Marked `integration`: these need the one-time Parquet conversion
(`python -m copilot.replay.adapters.pai`) and the materialised attribution table.
They skip cleanly when either is absent, so a clean clone still goes green.

The failures these guard against are all silent. A join that fans out, an orphan
that drops, a filter that never ran -- none of them raise. They just make every
co-location number quietly wrong, which is worse than a crash because it ships.
"""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from copilot.attribution.context import AttributionBuilder
from copilot.config import get_settings
from copilot.models import TIER_B_PROVENANCE, AttributionContext
from copilot.replay.adapters.pai import parquet_dir, parquet_ready
from copilot.store import Store

SETTINGS = get_settings()

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not parquet_ready(SETTINGS) or not Path(SETTINGS.db_path).exists(),
        reason="Substrate B Parquet / materialised attribution table not built",
    ),
]


@pytest.fixture(scope="module")
def store():
    s = Store(SETTINGS.db_path)
    s.register_parquet(parquet_dir(SETTINGS))
    yield s
    s.close()


@pytest.fixture(scope="module")
def builder(store: Store) -> AttributionBuilder:
    return AttributionBuilder(store, SETTINGS)


@pytest.fixture(scope="module")
def busy_worker(store: Store) -> str:
    """A real worker that ACTUALLY HAS overlapping peers on its machine.

    The original selected on `machine_num_worker > 4` with an unordered LIMIT 1.
    machine_num_worker is a lifetime average, so the row it happened to return
    had exactly ONE overlapping co-tenant and ZERO gpu-sharing peers -- which
    made `test_gpu_sharing_requires_same_machine_and_gpu_name` assert a property
    of an empty list for the entire life of the file. `all([])` is True.

    This is the same unordered-LIMIT-1 mistake that picked a random restart
    segment out of the 6,065 duplicate worker_names. Order by the thing the
    fixture is actually supposed to maximise.
    """
    rows = store.raw(
        """
        SELECT a.worker_name, count(*) AS overlapping
        FROM attribution a
        JOIN attribution b
          ON a.machine = b.machine
         AND a.worker_name <> b.worker_name
         AND a.start_time < b.end_time
         AND b.start_time < a.end_time
        WHERE a.gpu_name IS NOT NULL AND a.gpu_name <> ''
        GROUP BY a.worker_name
        ORDER BY overlapping DESC
        LIMIT 1
        """
    )
    if not rows:
        pytest.skip("no worker with overlapping co-tenants in the trace")
    return str(rows[0][0])


@pytest.fixture(scope="module")
def gpu_sharing_worker(store: Store) -> str:
    """A worker that shares a `gpu_name` with a TIME-OVERLAPPING peer.

    Separate from `busy_worker` because sharing a machine and sharing a device
    are different conditions, and the test that needs the second one was silently
    getting the first.
    """
    rows = store.raw(
        """
        SELECT a.worker_name, count(*) AS peers
        FROM attribution a
        JOIN attribution b
          ON a.machine = b.machine
         AND a.gpu_name = b.gpu_name
         AND a.worker_name <> b.worker_name
         AND a.start_time < b.end_time
         AND b.start_time < a.end_time
        WHERE a.gpu_name IS NOT NULL AND a.gpu_name <> ''
        GROUP BY a.worker_name
        ORDER BY peers DESC
        LIMIT 1
        """
    )
    if not rows:
        pytest.skip("no gpu-sharing worker in the trace")
    return str(rows[0][0])


class TestJoinIntegrity:
    def test_zero_orphan_joins(self, store: Store) -> None:
        """A silent orphan drop biases every co-location statistic downstream."""
        integrity = store.join_integrity()

        assert integrity["orphans"] == 0, store.orphan_worker_names()

    def test_zero_fanout(self, store: Store) -> None:
        """Rows in must equal rows out, minus the deliberate CPU-only exclusion.

        MEASURED: machine_metric has 2 worker_names carrying duplicate rows, and
        joining them raw inflated the view by 3. Small, silent, and exactly the
        shape of the inst_id disaster this module exists to avoid.
        """
        integrity = store.join_integrity()

        assert integrity["fanout"] == 0
        assert (
            integrity["attribution_rows"] == integrity["instances"] - integrity["excluded_cpu_only"]
        )

    def test_never_joins_on_inst_id(self, store: Store) -> None:
        """inst_id is a JOB id, not an instance id. Joining on it fans out.

        It is not carried in the Parquet at all, so the mistake is unavailable
        rather than merely discouraged -- assert that, since a future edit could
        re-add the column and quietly make it possible again.
        """
        columns = {r[0] for r in store.raw("DESCRIBE attribution")}

        assert "inst_id" not in columns
        assert "worker_name" in columns

    def test_repeated_worker_names_get_an_aggregated_lifetime(
        self, builder: AttributionBuilder, store: Store
    ) -> None:
        """MEASURED: 6,065 worker_names appear as several sequential instance
        records -- restarts of one worker, up to 15 segments, contiguous in time
        on a single machine.

        A `LIMIT 1` lookup picks one segment at random and reports a lifetime of
        minutes for a worker that ran for hours, which then silently wrecks every
        peer-overlap calculation. The context must span all segments.
        """
        repeated = store.raw(
            "SELECT worker_name, count(*) c, min(start_time), max(end_time) "
            "FROM attribution GROUP BY worker_name HAVING c > 1 "
            "ORDER BY c DESC LIMIT 1"
        )
        if not repeated:
            pytest.skip("no repeated worker_names in this trace subset")

        worker, segments, first_start, last_end = repeated[0]
        assert segments > 1

        ctx = builder.build(str(worker))
        longest_segment = store.raw(
            "SELECT max(end_time - start_time) FROM attribution WHERE worker_name = ?",
            [worker],
        )[0][0]

        # Peers are matched against the FULL lifetime, not one segment of it.
        peers_full = builder._peers(ctx.machine, str(worker), first_start, last_end, None)
        assert len(ctx.colocated_peers) == len(peers_full)
        assert float(last_end) - float(first_start) > float(longest_segment)

    def test_repeated_worker_lookup_is_deterministic(
        self, builder: AttributionBuilder, store: Store
    ) -> None:
        """Two builds of the same worker must agree, or the demo is not
        reproducible and the benchmark is not joinable."""
        repeated = store.raw(
            "SELECT worker_name FROM attribution GROUP BY worker_name "
            "HAVING count(*) > 1 ORDER BY count(*) DESC LIMIT 1"
        )
        if not repeated:
            pytest.skip("no repeated worker_names in this trace subset")

        first = builder.build(str(repeated[0][0]))
        second = builder.build(str(repeated[0][0]))

        assert first.model_dump() == second.model_dump()


class TestFilters:
    def test_filters_cpu_only_machines(self, store: Store) -> None:
        """pai_machine_spec contains rows with gpu_type='CPU', cap_gpu=0."""
        assert store.raw("SELECT count(*) FROM attribution WHERE cap_gpu <= 0")[0][0] == 0
        # ...and the exclusion is real, not vacuous: such machines DO exist.
        assert store.raw("SELECT count(*) FROM machine_spec WHERE cap_gpu = 0")[0][0] > 0

    def test_filters_zero_gpu_util(self, store: Store) -> None:
        """gpu_wrk_util=0 is common and poisons cohort medians."""
        zero = store.raw(
            "SELECT count(*) FROM attribution WHERE gpu_wrk_util IS NOT NULL AND gpu_wrk_util <= 0"
        )

        assert zero[0][0] == 0

    def test_filters_to_worker_tasks(self, store: Store) -> None:
        """A parameter server and a worker are not comparable; mixing them
        manufactures fake stragglers out of a role difference."""
        non_worker = store.raw("SELECT count(*) FROM sensor WHERE task_name <> 'worker'")

        assert non_worker[0][0] == 0


class TestPeers:
    def test_colocated_peers_require_lifetime_overlap(
        self, builder: AttributionBuilder, busy_worker: str
    ) -> None:
        """Two instances that used the same machine months apart never contended
        for anything. Counting them would inflate every interference claim."""
        ctx = builder.build(busy_worker)

        assert ctx.colocated_peers, "fixture must have peers or this asserts nothing"
        assert all(p.overlap_s > 0 for p in ctx.colocated_peers)

    def test_peers_exclude_the_suspect_itself(
        self, builder: AttributionBuilder, busy_worker: str
    ) -> None:
        ctx = builder.build(busy_worker)

        assert ctx.colocated_peers
        assert all(p.worker_name != busy_worker for p in ctx.colocated_peers)

    def test_gpu_sharing_requires_same_machine_and_gpu_name(
        self, builder: AttributionBuilder, gpu_sharing_worker: str
    ) -> None:
        """THIS TEST HAD NEVER RUN ITS OWN PREDICATE. Its fixture worker had zero
        gpu-sharing peers, so `all([])` returned True on every invocation since
        the file was written. It now uses a worker that genuinely shares a
        device, and asserts it has peers before asserting anything about them."""
        ctx = builder.build(gpu_sharing_worker)

        assert ctx.gpu_sharing_peers, "fixture must share a device or this asserts nothing"
        assert all(p.gpu_name == ctx.gpu_name for p in ctx.gpu_sharing_peers)
        assert all(p.worker_name != gpu_sharing_worker for p in ctx.gpu_sharing_peers)


class TestProvenance:
    def test_provenance_always_set(self, builder: AttributionBuilder, busy_worker: str) -> None:
        """AttributionContext.provenance must never be empty. The console renders
        a chip from it and the agent prompt keys off it. Removing it enables the
        cross-substrate overclaim (RISK_ANALYSIS R-05)."""
        ctx = builder.build(busy_worker)

        assert ctx.provenance == TIER_B_PROVENANCE
        assert ctx.caveat

    def test_caveat_states_there_is_no_join_key(
        self, builder: AttributionBuilder, busy_worker: str
    ) -> None:
        """The caveat has to say the thing, not gesture at it. This is the text a
        judge is shown when asking 'how do you know that was the cause?'."""
        caveat = builder.build(busy_worker).caveat.lower()

        assert "no join key" in caveat
        assert "never the cause" in caveat

    def test_provenance_survives_serialisation(
        self, builder: AttributionBuilder, busy_worker: str
    ) -> None:
        """It crosses the WebSocket to the console, which renders the chip."""
        payload = builder.build(busy_worker).model_dump()

        assert payload["provenance"] == TIER_B_PROVENANCE
        assert payload["caveat"]


def test_default_context_carries_provenance_without_being_asked() -> None:
    """A context built by any future code path still carries it. Runs even
    without the Parquet, because it is about the contract, not the data."""
    ctx = AttributionContext(
        worker_name="w",
        machine="m",
        gpu_name=None,
        colocated_workers=1.0,
        machine_load_1=0.0,
        machine_cpu_iowait=0.0,
        machine_gpu_pct=0.0,
        plan_gpu_pct=None,
        gpu_wrk_util_pct=None,
        gpu_type="MISC",
        cap_gpu=2,
    )

    assert ctx.provenance == TIER_B_PROVENANCE
    assert "no join key" in ctx.caveat.lower()


class TestGpuType:
    def test_actual_gpu_type_is_never_null(self, store: Store) -> None:
        """MEASURED: machine_spec.gpu_type is populated for all 1,897 machines,
        so hardware attribution is always available."""
        nulls = store.raw("SELECT count(*) FROM attribution WHERE gpu_type IS NULL")

        assert nulls[0][0] == 0

    def test_requested_gpu_type_may_be_null_and_is_not_backfilled(self, store: Store) -> None:
        """task.gpu_type is null on 16.6% of tasks. Null means NO TYPE WAS
        REQUESTED -- information, not missing data. Back-filling it from the
        actual type would invent a user intent and destroy the plan-vs-actual
        comparison the field exists for."""
        rows = store.raw(
            "SELECT count(*) FROM attribution "
            "WHERE gpu_type_requested IS NULL AND gpu_type IS NOT NULL"
        )

        assert rows[0][0] > 0, "expected some tasks with no requested GPU type"


class TestPerformance:
    def test_context_assembles_under_200ms(self, builder: AttributionBuilder, store: Store) -> None:
        """The acceptance bar for Phase 3. As a view over 5 Parquet files this
        took 12 SECONDS; this is what materialising and ordering bought."""
        workers = [
            r[0]
            for r in store.raw(
                "SELECT worker_name FROM attribution "
                "WHERE machine_num_worker > 4 AND gpu_name IS NOT NULL LIMIT 8"
            )
        ]
        timings = []
        for worker in workers:
            started = time.perf_counter()
            builder.build(worker)
            timings.append((time.perf_counter() - started) * 1000)

        assert max(timings) < 200.0, f"slowest build {max(timings):.0f} ms: {timings}"


class TestCohortOutliers:
    def test_uses_median_and_mad(self, builder: AttributionBuilder, store: Store) -> None:
        """Same reasoning as detect/: with one bad instance in a cohort, mean and
        stdev are both dragged by the outlier being measured."""
        job = store.raw(
            "SELECT job_name FROM attribution WHERE inst_num >= 4 "
            "GROUP BY job_name HAVING count(*) >= 4 LIMIT 1"
        )
        if not job:
            pytest.skip("no cohort of 4+ in the trace subset")

        outliers = builder.cohort_outliers(str(job[0][0]))

        assert outliers
        assert all(o["provenance"] == TIER_B_PROVENANCE for o in outliers)
        assert all("modified_z" in o and "cohort_median_s" in o for o in outliers)

    def test_zero_mad_drops_the_z_score_not_the_whole_cohort(
        self, builder: AttributionBuilder, store: Store
    ) -> None:
        """MAD == 0 means over half the cohort finished in identical time. That
        kills the z-score but not the divergence. Returning [] would report 'no
        outliers', which reads exactly like a clean cohort."""
        jobs = store.raw(
            # ORDER BY, because an unordered LIMIT made this test skip on some
            # runs and run on others -- coverage that varies per invocation is
            # not coverage.
            #
            # ASCENDING by cohort size. MAD == 0 needs over half the cohort to
            # share an identical duration, which happens in SMALL cohorts; the
            # first ordering tried here was DESC and found none in 200 jobs,
            # which would have looked like "the case does not occur" rather than
            # "we searched the wrong end". There are 4 such cohorts among the
            # 300 smallest, the first at size 4.
            "SELECT job_name, count(*) AS n FROM attribution WHERE duration_s > 0 "
            "GROUP BY job_name HAVING count(*) >= 4 ORDER BY n ASC, job_name LIMIT 300"
        )
        for job, _n in jobs:
            outliers = builder.cohort_outliers(str(job))
            if outliers and outliers[0]["cohort_mad_s"] == 0:
                assert all(o["modified_z"] is None for o in outliers)
                assert all(o["divergence_pct"] is not None for o in outliers)
                return
        pytest.skip("no zero-MAD cohort in the sampled jobs")

    def test_abstains_below_min_cohort(self, builder: AttributionBuilder) -> None:
        assert builder.cohort_outliers("no-such-job") == []


def test_unknown_worker_fails_loudly(builder: AttributionBuilder) -> None:
    """Returning an empty context would let the agent reason about nothing at all
    and never notice."""
    with pytest.raises(KeyError, match="not found"):
        builder.build("definitely-not-a-real-worker-name")
