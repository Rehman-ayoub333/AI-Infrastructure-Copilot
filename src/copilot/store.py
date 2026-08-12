"""DuckDB access layer.

Why DuckDB: columnar analytics over millions of telemetry rows, embedded, zero server
setup, works offline on a laptop. That last property is why the demo can't fail.

This module owns the schema. Detectors and agent tools both go through the query
helpers here -- nobody else opens a connection.

TODO T-04: implement everything below.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

import duckdb
import pyarrow as pa

from copilot.models import Metric, TelemetrySample, Window

if TYPE_CHECKING:
    from collections.abc import Iterable

# NO INDEXES, deliberately -- SYSTEM_DESIGN.md section 6 says "no index tuning
# until profiling shows a need", and profiling showed the opposite need.
#
# MEASURED, 100k rows: insert takes 0.88s with the three ART indexes the stub
# declared, 0.18s without them. A 5x write penalty. DuckDB is columnar and
# already prunes range scans on ts via zone maps, and every query in this module
# is a range scan rather than a point lookup, so the indexes bought nothing on
# the read side. Re-add one only with a profile showing it helps a real query.
SCHEMA = """
CREATE TABLE IF NOT EXISTS samples (
    ts          DOUBLE  NOT NULL,
    node_id     VARCHAR NOT NULL,
    device_id   VARCHAR,
    rank        INTEGER,
    job_id      VARCHAR NOT NULL,
    metric      VARCHAR NOT NULL,
    value       DOUBLE  NOT NULL
);
"""


class Store:
    """Thin DuckDB wrapper. Construct once per process; pass it around."""

    def __init__(self, db_path: Path | str = ":memory:") -> None:
        self._conn = duckdb.connect(str(db_path))
        self._conn.execute(SCHEMA)
        # pyarrow lazily initialises its type/allocator machinery on the FIRST
        # pa.array call in a process, which MEASURED at ~1.3s -- more than the
        # entire budget for a 100k insert. It is a one-time cost, not a
        # throughput cost, so pay it here at construction rather than letting it
        # land on the first window of a run and look like a stalled detector.
        pa.array([0.0], type=pa.float64())

    # ------------------------------------------------------------------ write

    def insert_samples(self, samples: Iterable[TelemetrySample]) -> int:
        """Bulk insert. Batch these -- row-at-a-time inserts will not keep up with
        60x replay speed.

        Returns number of rows written.
        """
        batch = list(samples)
        if not batch:
            return 0

        # COLUMNAR HANDOFF VIA ARROW, not executemany.
        #
        # executemany looks like a bulk insert but DuckDB still binds and
        # executes per row: MEASURED at ~270s for 100k rows -- 270x over budget,
        # and it would fall behind the stream at 60x replay. Handing DuckDB one
        # Arrow table does the same 100k in ~0.1s of column building plus ~0.2s
        # of insert. tests/test_store.py pins the budget.
        table = pa.table(
            {
                "ts": pa.array([s.ts for s in batch], type=pa.float64()),
                "node_id": pa.array([s.node_id for s in batch], type=pa.string()),
                "device_id": pa.array([s.device_id for s in batch], type=pa.string()),
                "rank": pa.array([s.rank for s in batch], type=pa.int32()),
                "job_id": pa.array([s.job_id for s in batch], type=pa.string()),
                "metric": pa.array([str(s.metric) for s in batch], type=pa.string()),
                "value": pa.array([s.value for s in batch], type=pa.float64()),
            }
        )
        self._conn.register("_incoming_samples", table)
        try:
            self._conn.execute(
                "INSERT INTO samples (ts, node_id, device_id, rank, job_id, metric, value) "
                "SELECT ts, node_id, device_id, rank, job_id, metric, value "
                "FROM _incoming_samples"
            )
        finally:
            self._conn.unregister("_incoming_samples")
        return len(batch)

    def clear_job(self, job_id: str) -> int:
        """Delete every sample for one job. Returns rows removed.

        THE REPLAY MUST BE IDEMPOTENT AND IT WAS NOT. `insert_samples` appends,
        the demo store is a FILE (data/copilot.duckdb, not :memory:), and
        nothing deleted first -- so a second `make demo`, or simply pressing a
        job twice in the console, left 6000 rows where the trace has 3000.

        Detection survives that by luck: the pipeline windows the in-memory
        batch and never reads back. THE AGENT'S TOOLS DO READ BACK, so a live
        diagnosis on the second run of the day would have queried a doubled
        cohort and reported medians over duplicated samples -- silently, and
        with real-looking numbers.

        Called by the orchestrator immediately before insert. Cheap: DuckDB
        deletes 3000 rows on an indexed predicate in well under a millisecond.
        """
        row = self._conn.execute(
            "SELECT count(*) FROM samples WHERE job_id = ?", [job_id]
        ).fetchone()
        removed = int(row[0]) if row else 0
        if removed:
            self._conn.execute("DELETE FROM samples WHERE job_id = ?", [job_id])
        return removed

    # ------------------------------------------------------------------ read

    def samples_in_window(
        self, job_id: str, start_ts: float, end_ts: float, metrics: list[Metric] | None = None
    ) -> Window:
        """Assemble a Window for the detector pipeline.

        HALF-OPEN [start_ts, end_ts). Windows tile the timeline, so a closed
        interval would put every boundary sample in two windows -- double-counting
        it in both cohort medians and quietly biasing the divergence either side
        of every boundary.
        """
        sql = (
            "SELECT ts, node_id, device_id, rank, job_id, metric, value FROM samples "
            "WHERE job_id = ? AND ts >= ? AND ts < ?"
        )
        params: list[Any] = [job_id, start_ts, end_ts]
        if metrics:
            placeholders = ", ".join("?" for _ in metrics)
            sql += f" AND metric IN ({placeholders})"
            params.extend(str(m) for m in metrics)
        sql += " ORDER BY ts, rank"

        samples = [
            TelemetrySample(
                ts=r[0],
                node_id=r[1],
                device_id=r[2],
                rank=r[3],
                job_id=r[4],
                metric=Metric(r[5]),
                value=r[6],
            )
            for r in self._conn.execute(sql, params).fetchall()
        ]
        return Window(start_ts=start_ts, end_ts=end_ts, job_id=job_id, samples=samples)

    def metric_series(
        self,
        job_id: str,
        metric: Metric,
        start_ts: float,
        end_ts: float,
        rank: int | None = None,
        node_id: str | None = None,
    ) -> list[tuple[float, float]]:
        """(ts, value) pairs. Backs the `query_metric_window` agent tool."""
        sql = "SELECT ts, value FROM samples WHERE job_id = ? AND metric = ? AND ts >= ? AND ts < ?"
        params: list[Any] = [job_id, str(metric), start_ts, end_ts]
        if rank is not None:
            sql += " AND rank = ?"
            params.append(rank)
        if node_id is not None:
            sql += " AND node_id = ?"
            params.append(node_id)
        sql += " ORDER BY ts"
        return [(float(r[0]), float(r[1])) for r in self._conn.execute(sql, params).fetchall()]

    def rank_cohort_stats(
        self, job_id: str, metric: Metric, start_ts: float, end_ts: float
    ) -> dict[int, dict[str, float]]:
        """Per-rank statistics over the range. Backs `compare_ranks` and the
        divergence detector.

        Returns {rank: {"median": .., "mad": .., "count": .., "variance": ..}}

        MEDIAN AND MAD, NOT MEAN AND STDEV. With one bad worker in ten, both
        mean and stdev are dragged by the very outlier being measured, which
        systematically understates it. `mean` is returned too, but only so a
        test can prove the two differ on real data -- nothing decides on it.
        """
        rows = self._conn.execute(
            "SELECT rank, "
            "       median(value)          AS med, "
            "       avg(value)             AS mean, "
            "       count(*)               AS n, "
            "       coalesce(var_pop(value), 0.0) AS var "
            "FROM samples "
            "WHERE job_id = ? AND metric = ? AND ts >= ? AND ts < ? AND rank IS NOT NULL "
            "GROUP BY rank ORDER BY rank",
            [job_id, str(metric), start_ts, end_ts],
        ).fetchall()

        out: dict[int, dict[str, float]] = {}
        for rank, med, mean, n, var in rows:
            # MAD needs a second pass: DuckDB has no median-absolute-deviation
            # aggregate. Cheap here -- one window is ~12 rows per rank.
            mad_row = self._conn.execute(
                "SELECT median(abs(value - ?)) FROM samples "
                "WHERE job_id = ? AND metric = ? AND ts >= ? AND ts < ? AND rank = ?",
                [med, job_id, str(metric), start_ts, end_ts, rank],
            ).fetchone()
            mad = mad_row[0] if mad_row else None
            out[int(rank)] = {
                "median": float(med),
                "mad": float(mad or 0.0),
                "mean": float(mean),
                "count": float(n),
                "variance": float(var or 0.0),
            }
        return out

    # ------------------------------------------------------- substrate B

    def register_parquet(self, parquet_dir: Path, materialize: bool = True) -> None:
        """Register the Substrate B Parquet files and build `attribution`.

        The source tables stay VIEWS over Parquet -- no import wait, and a view
        cannot go stale (SYSTEM_DESIGN section 6).

        `attribution` is MATERIALISED, which reverses that section's default on
        measured grounds. M-03 already anticipated it: "Materialise `attribution`
        if profiling demands it." Profiling demanded it.

        MEASURED, one context build against a 200 ms budget:

            as a VIEW over 5 Parquet files          12,000 ms   (60x over)
            materialised, unordered, no index          211 ms   (still over)
            materialised, ORDER BY machine, no index   114 ms median / 6,999 ms max
            materialised, ORDER BY machine + index      24 ms median /    68 ms max

        Both parts matter and they do different jobs. ORDER BY machine clusters
        each machine's instances into contiguous row groups so the peer lookup
        prunes by zone map -- without it the tail is 7 seconds. The worker_name
        index serves the suspect lookup, which is a point query into 4.8M rows.

        Building costs ~95 s, so it is PERSISTED: pass a real db_path and the
        build happens once, ever. Subsequent processes open it instantly. A
        memory-backed Store rebuilds each time, which is fine for tests.

        Pass materialize=False for the original view semantics.
        """
        missing = [
            t
            for t in (
                "pai_instance_table",
                "pai_sensor_table",
                "pai_machine_metric",
                "pai_machine_spec",
                "pai_task_table",
            )
            if not (parquet_dir / f"{t}.parquet").exists()
        ]
        if missing:
            raise FileNotFoundError(
                f"Substrate B Parquet missing: {missing}. Run "
                "`python -m copilot.replay.adapters.pai` once to build it."
            )

        for table in (
            "pai_instance_table",
            "pai_sensor_table",
            "pai_machine_metric",
            "pai_machine_spec",
            "pai_task_table",
        ):
            path = (parquet_dir / f"{table}.parquet").as_posix()
            short = table.removeprefix("pai_").removesuffix("_table")
            self._conn.execute(
                f"CREATE OR REPLACE VIEW {short} AS SELECT * FROM read_parquet('{path}')"
            )

        # THE JOIN KEY IS worker_name, NEVER inst_id.
        #
        # inst_id is a JOB identifier repeated across every instance of a job.
        # Joining on it produces a cartesian product that looks plausible and
        # raises nothing -- M-08 lists it first among failure cases. It is not
        # even carried in the Parquet, so the mistake is now unavailable.
        #
        # cap_gpu > 0 is applied HERE rather than at conversion, so that a
        # CPU-only machine (correctly excluded) stays distinguishable from a
        # machine missing entirely (a real orphan, which must be zero).
        if materialize and self._attribution_is_built():
            # Touch the index and one row group so the FIRST real request is not
            # the one that pays to page the table in from disk. MEASURED: without
            # this the first build() is 290 ms and every later one is under 80.
            # A demo's first anomaly is exactly the call you cannot afford to be
            # the slow one.
            self._conn.execute(
                "SELECT worker_name, machine FROM attribution "
                "WHERE worker_name = (SELECT worker_name FROM attribution LIMIT 1)"
            ).fetchall()
            return

        kind = "TABLE" if materialize else "VIEW"
        self._conn.execute(f"DROP {kind} IF EXISTS attribution")
        self._conn.execute(
            f"""
            CREATE {kind} attribution AS
            SELECT
                i.worker_name,
                i.job_name,
                i.machine,
                i.status,
                i.start_time,
                i.end_time,
                (i.end_time - i.start_time)        AS duration_s,
                s.gpu_name,
                s.gpu_wrk_util,
                s.cpu_usage,
                s.read_count,
                s.write_count,
                m.machine_num_worker,
                m.machine_load_1,
                m.machine_cpu_iowait,
                m.machine_gpu,
                sp.gpu_type,
                sp.cap_gpu,
                t.plan_gpu,
                t.inst_num,
                t.gpu_type                          AS gpu_type_requested
            FROM instance i
            LEFT JOIN sensor         s  ON s.worker_name = i.worker_name
            -- machine_metric is DEDUPLICATED before the join. MEASURED: 2 of its
            -- ~2M worker_names carry more than one row, and joining them raw
            -- fans the view out by 3 rows. Tiny, and exactly the kind of silent
            -- inflation that makes every co-location statistic slightly wrong
            -- with nothing to show for it. One row per worker, latest window,
            -- chosen deterministically so runs stay reproducible.
            LEFT JOIN (
                SELECT * FROM (
                    SELECT *, row_number() OVER (
                        PARTITION BY worker_name ORDER BY end_time DESC, start_time DESC
                    ) AS _rn
                    FROM machine_metric
                ) WHERE _rn = 1
            ) m ON m.worker_name = i.worker_name
            JOIN      machine_spec   sp ON sp.machine    = i.machine AND sp.cap_gpu > 0
            LEFT JOIN task           t  ON t.job_name    = i.job_name
            -- Clusters each machine's instances into contiguous row groups so
            -- the peer lookup prunes by zone map. Without it the tail latency
            -- is 7 SECONDS; with it, 68 ms.
            ORDER BY i.machine
            """
        )

        if materialize:
            # ONE index, on worker_name -- and none at all on `samples`. That is
            # the access pattern talking, not inconsistency. `samples` is read by
            # time RANGE, which zone maps already prune, so indexes there cost 5x
            # on write and bought nothing. The suspect lookup here is an exact
            # point query into 4.8M rows, which is what an ART index is for.
            # No index on `machine`: ORDER BY already handles that access path,
            # and adding it doubled build time for no measured gain.
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_attr_worker ON attribution(worker_name)"
            )

    def _attribution_is_built(self) -> bool:
        """True when a persisted attribution table is already present."""
        row = self._conn.execute(
            "SELECT count(*) FROM duckdb_tables() WHERE table_name = 'attribution'"
        ).fetchone()
        if not row or not row[0]:
            return False
        populated = self._conn.execute("SELECT count(*) FROM attribution LIMIT 1").fetchone()
        return bool(populated and populated[0])

    def join_integrity(self) -> dict[str, int]:
        """Row accounting across the attribution join. All three must reconcile.

        A join that fans out raises nothing and looks plausible -- it just makes
        every downstream statistic quietly wrong. This is the check that would
        have caught joining on `inst_id`.
        """
        instances = self._conn.execute("SELECT count(*) FROM instance").fetchone()
        cpu_only = self._conn.execute(
            "SELECT count(*) FROM instance i JOIN machine_spec sp ON sp.machine = i.machine "
            "WHERE sp.cap_gpu = 0"
        ).fetchone()
        attributed = self._conn.execute("SELECT count(*) FROM attribution").fetchone()
        orphans = self._conn.execute(
            "SELECT count(*) FROM instance i "
            "LEFT JOIN machine_spec sp ON sp.machine = i.machine WHERE sp.machine IS NULL"
        ).fetchone()

        n_inst = int(instances[0]) if instances else 0
        n_cpu = int(cpu_only[0]) if cpu_only else 0
        n_attr = int(attributed[0]) if attributed else 0
        return {
            "instances": n_inst,
            "excluded_cpu_only": n_cpu,
            "orphans": int(orphans[0]) if orphans else 0,
            "attribution_rows": n_attr,
            # Zero means the join neither dropped nor duplicated anything.
            "fanout": n_attr - (n_inst - n_cpu),
        }

    def has_attribution(self) -> bool:
        """Is Substrate B available on THIS connection?

        Cheap: one catalogue lookup on the connection already open. The
        module-level `attribution_ready()` answers the same question by opening
        the database file, which is right for preflight and the build CLI but
        wrong for anything constructed per-anomaly -- it was reopening a
        4.8M-row file on every ToolRegistry.
        """
        row = self._conn.execute(
            "SELECT count(*) FROM duckdb_tables() WHERE table_name = 'attribution'"
        ).fetchone()
        return bool(row and row[0])

    def orphan_worker_names(self, limit: int = 5) -> list[str]:
        """Instances whose machine has no `machine_spec` row.

        A silent orphan drop biases every co-location statistic downstream, so
        this is asserted rather than hoped for (M-08).
        """
        rows = self._conn.execute(
            "SELECT i.worker_name FROM instance i "
            "LEFT JOIN machine_spec sp ON sp.machine = i.machine "
            "WHERE sp.machine IS NULL LIMIT ?",
            [limit],
        ).fetchall()
        return [r[0] for r in rows]

    def raw(self, sql: str, params: list[Any] | None = None) -> list[tuple[Any, ...]]:
        """Escape hatch for the benchmark harness. Do NOT use from detectors or
        agent tools -- they go through the typed helpers so they stay testable."""
        return self._conn.execute(sql, params or []).fetchall()

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> Store:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
