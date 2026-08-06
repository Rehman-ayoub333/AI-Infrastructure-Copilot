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
