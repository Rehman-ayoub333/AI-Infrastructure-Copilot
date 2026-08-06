"""Assemble causal context for a suspect instance — M-08.

This is what makes root-cause analysis founded rather than illustrative. On
Substrate B the chain `instance -> machine -> co-location / GPU sharing / I/O`
is a genuine join, so the agent's claim rests on data rather than on plausible
narration.

WHAT THIS MODULE MAY NOT DO
---------------------------
It may not assert that any of this caused a Substrate A worker's problem. The
two substrates share NO join key. Every context carries `provenance` and
`caveat` for that reason, and they are enforcement layer 1 of the 4 that exist
because RISK_ANALYSIS R-05 is the highest residual risk in the project.

The phrasing that survives a judge is "consistent with", never "because".
"""

from __future__ import annotations

import time
from pathlib import Path

import duckdb
import structlog

from copilot.config import Settings, get_settings
from copilot.models import TIER_B_CAVEAT, TIER_B_PROVENANCE, AttributionContext, Peer
from copilot.store import Store

log = structlog.get_logger(__name__)

#: Bound on peers returned. A machine hosts many instances over its lifetime and
#: the agent's tool budget is ~800 tokens per result (T-22).
MAX_PEERS = 12


def attribution_ready(settings: Settings | None = None) -> bool:
    """True when Substrate B is usable: Parquet converted AND table materialised.

    Everything downstream must ASK before assuming. The Parquet conversion and
    the ~95 s attribution build both land in gitignored `data/`, so a clean clone
    has neither, and the demo has to run on a machine that has never built them
    (SYSTEM_DESIGN section 9: every failure degrades to a still-demoable state).
    """
    from copilot.replay.adapters.pai import parquet_ready

    s = settings or get_settings()
    if not parquet_ready(s):
        return False
    if not Path(s.db_path).exists():
        return False
    try:
        store = Store(s.db_path)
    except duckdb.Error:
        return False
    try:
        row = store.raw("SELECT count(*) FROM duckdb_tables() WHERE table_name = 'attribution'")
        return bool(row and row[0][0])
    except duckdb.Error:
        return False
    finally:
        store.close()


def build_attribution(settings: Settings | None = None) -> dict[str, int]:
    """Materialise the attribution table into the persisted DuckDB file.

    Costs ~95 s and is done ONCE, ever. Called by `make setup`.
    """
    from copilot.replay.adapters.pai import parquet_dir

    s = settings or get_settings()
    s.db_path.parent.mkdir(parents=True, exist_ok=True)
    store = Store(s.db_path)
    try:
        store.register_parquet(parquet_dir(s))
        return store.join_integrity()
    finally:
        store.close()


class AttributionBuilder:
    def __init__(self, store: Store, settings: Settings | None = None) -> None:
        self.store = store
        self.settings = settings or get_settings()

    def build(self, worker_name: str) -> AttributionContext:
        """Assemble context for one instance.

        1. instance -> machine   (pai_instance_table)
        2. join sensor           ON worker_name -> gpu_name, gpu_wrk_util
        3. join machine_metric   ON worker_name -> num_worker, load_1, iowait
        4. join machine_spec     ON machine     -> gpu_type, cap_gpu
        5. colocated_peers       = same machine, OVERLAPPING lifetime
        6. gpu_sharing_peers     = same machine AND same gpu_name

        NEVER joins on `inst_id` -- it is a JOB id and fans out silently. The
        column is not carried in the Parquet at all, so the mistake is
        unavailable rather than merely discouraged.
        """
        started = time.perf_counter()

        # A worker_name can appear as SEVERAL sequential instance records --
        # MEASURED: 6,065 of them do, up to 15 segments each, with contiguous
        # start/end times on one machine. They are restarts of the same worker,
        # not different workers. `LIMIT 1` over that picks a segment at random
        # and reports a lifetime minutes long for a worker that ran for hours,
        # which then silently wrecks every peer-overlap calculation.
        #
        # So the lifetime is AGGREGATED across segments, and the rest is taken
        # from the longest segment. Verified: no worker_name spans more than one
        # machine, so `machine` and the sensor/machine_metric facts are
        # unambiguous.
        row = self.store.raw(
            "SELECT any_value(worker_name), any_value(job_name), any_value(machine), "
            "       min(start_time), max(end_time), "
            "       arg_max(gpu_name, end_time - start_time), "
            "       any_value(gpu_wrk_util), any_value(machine_num_worker), "
            "       any_value(machine_load_1), any_value(machine_cpu_iowait), "
            "       any_value(machine_gpu), any_value(gpu_type), any_value(cap_gpu), "
            "       any_value(plan_gpu), any_value(gpu_type_requested) "
            "FROM attribution WHERE worker_name = ? GROUP BY worker_name",
            [worker_name],
        )
        if not row:
            raise KeyError(
                f"worker_name {worker_name!r} not found in the attribution view. It may be "
                "a parameter server (filtered out), on a CPU-only machine (cap_gpu=0), or "
                "absent from the trace."
            )

        (
            wname,
            _job_name,
            machine,
            start_time,
            end_time,
            gpu_name,
            gpu_wrk_util,
            num_worker,
            load_1,
            iowait,
            machine_gpu,
            gpu_type,
            cap_gpu,
            plan_gpu,
            gpu_type_requested,
        ) = row[0]

        colocated = self._peers(machine, wname, start_time, end_time, gpu_name=None)
        sharing = self._peers(machine, wname, start_time, end_time, gpu_name=gpu_name)

        context = AttributionContext(
            worker_name=wname,
            machine=machine,
            gpu_name=gpu_name,
            colocated_workers=float(num_worker or 0.0),
            machine_load_1=float(load_1 or 0.0),
            machine_cpu_iowait=float(iowait or 0.0),
            machine_gpu_pct=float(machine_gpu or 0.0),
            plan_gpu_pct=None if plan_gpu is None else float(plan_gpu),
            gpu_wrk_util_pct=None if gpu_wrk_util is None else float(gpu_wrk_util),
            # ACTUAL hardware. Measured never-null across all 1,897 machines.
            gpu_type=str(gpu_type),
            # REQUESTED type. Null means the user asked for nothing, which is a
            # fact worth keeping -- never back-filled from gpu_type.
            gpu_type_requested=gpu_type_requested,
            cap_gpu=int(cap_gpu or 0),
            colocated_peers=colocated,
            gpu_sharing_peers=sharing,
            provenance=TIER_B_PROVENANCE,
            caveat=TIER_B_CAVEAT,
        )

        log.info(
            "attribution.built",
            worker_name=wname,
            machine=machine,
            colocated=len(colocated),
            gpu_sharing=len(sharing),
            elapsed_ms=round((time.perf_counter() - started) * 1000, 1),
        )
        return context

    def _peers(
        self,
        machine: str,
        worker_name: str,
        start_time: float,
        end_time: float,
        gpu_name: str | None,
    ) -> list[Peer]:
        """Peers on the same machine whose lifetime OVERLAPS the suspect's.

        Overlap is required, not mere co-residency: two instances that used the
        same machine months apart never contended for anything, and counting them
        as co-location would inflate every interference claim.

        Passing `gpu_name` narrows this to GPU sharing -- same machine AND same
        physical device, which is contention for the accelerator rather than the
        host.
        """
        gpu_clause = "AND gpu_name = ? " if gpu_name else ""
        params: list[object] = [end_time, start_time, machine, worker_name, end_time, start_time]
        if gpu_name:
            params.append(gpu_name)
        params.append(MAX_PEERS)

        rows = self.store.raw(
            "SELECT worker_name, job_name, gpu_name, gpu_wrk_util, "
            "       least(end_time, ?) - greatest(start_time, ?) AS overlap_s "
            "FROM attribution "
            "WHERE machine = ? AND worker_name <> ? "
            f"  AND start_time < ? AND end_time > ? {gpu_clause}"
            "ORDER BY overlap_s DESC LIMIT ?",
            params,
        )
        return [
            Peer(
                worker_name=r[0],
                job_name=r[1],
                gpu_name=r[2],
                gpu_wrk_util=None if r[3] is None else float(r[3]),
                overlap_s=float(r[4] or 0.0),
            )
            for r in rows
        ]

    def cohort_outliers(self, job_name: str) -> list[dict]:
        """Instance-duration outliers within one task cohort.

        Substrate B's detection signal: for a task with inst_num >= 4 and
        task_name == 'worker', instances in synchronous training should finish at
        similar times. Uses the SAME median/MAD reasoning as detect/ rather than a
        second implementation.

        NO time series here -- one duration per instance -- so no onset and no
        time-to-detect. This contributes scale and attribution, not latency.
        """
        rows = self.store.raw(
            "SELECT worker_name, machine, duration_s FROM attribution "
            "WHERE job_name = ? AND duration_s IS NOT NULL AND duration_s > 0 "
            "ORDER BY duration_s DESC",
            [job_name],
        )
        if len(rows) < self.settings.min_ranks_for_cohort:
            return []

        durations = sorted(float(r[2]) for r in rows)
        median = _median(durations)
        if median <= 0:
            return []

        # MAD == 0 means over half the cohort finished in exactly the same time.
        # That kills the z-score but NOT the divergence, so we drop only the
        # z-score -- the same guard divergence.py applies, for the same reason.
        # Returning [] here instead would report "no outliers" for a cohort we
        # simply declined to score, which reads identically to a clean cohort.
        mad = _median(sorted(abs(d - median) for d in durations))

        return [
            {
                "worker_name": worker_name,
                "machine": machine,
                "duration_s": float(duration),
                "cohort_median_s": median,
                "cohort_mad_s": mad,
                "divergence_pct": (float(duration) - median) / median * 100.0,
                "modified_z": (None if mad <= 0 else 0.6745 * (float(duration) - median) / mad),
                "provenance": TIER_B_PROVENANCE,
            }
            for worker_name, machine, duration in rows
        ]


def _median(ordered: list[float]) -> float:
    """Median of an ALREADY-SORTED list. Median/MAD, never mean/stdev."""
    if not ordered:
        return 0.0
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2.0
