"""Tier B adapter — the main PAI trace. Attribution context, NOT detection.

This trace contains NO time-series telemetry: pai_sensor_table and
pai_machine_metric are per-instance LIFETIME AGGREGATES, one row per instance.
Do not attempt to build a time series from them. See DATA_ANALYSIS.md section 1.

What it IS good for: attributing a suspect to a machine, and explaining WHY --
co-location, GPU sharing, I/O pressure, hardware generation.

THE JOIN KEY IS `worker_name`. NEVER `inst_id`.
`inst_id` is a JOB identifier that repeats across every instance of a job, so
joining on it fans out silently -- you get a plausible-looking result set that is
a cartesian product, and nothing errors. M-08 lists this first among failure
cases for a reason.

THESE FILES HAVE NO HEADER ROW. Column names come from the sibling `.header`
files. The Substrate A mini-batch CSVs do have headers; never share a loader.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

import duckdb
import structlog

from copilot.config import Settings, get_settings

log = structlog.get_logger(__name__)

#: One-time conversion target. `data/` is gitignored.
PARQUET_SUBDIR = "parquet"

TABLES = (
    "pai_task_table",
    "pai_instance_table",
    "pai_sensor_table",
    "pai_machine_metric",
    "pai_machine_spec",
)

#: MVP subset. Narrowing at conversion time is what keeps the Parquet under
#: 500 MB and every later query cheap. See DATA_SOURCES.md for what we drop.
NEEDED_COLUMNS: dict[str, list[str]] = {
    "pai_machine_spec": ["machine", "gpu_type", "cap_cpu", "cap_mem", "cap_gpu"],
    "pai_task_table": [
        "job_name",
        "task_name",
        "inst_num",
        "status",
        "start_time",
        "end_time",
        "plan_cpu",
        "plan_mem",
        "plan_gpu",
        "gpu_type",
    ],
    "pai_instance_table": [
        "job_name",
        # `inst_name` is deliberately dropped: 4.2M distinct values on 4.8M rows,
        # so it compresses badly and cost 180 MB of the Parquet on its own. It is
        # not in the attribution view (DATA_FLOW section 2) and `worker_name` is
        # the join key. `task_name` is dropped too -- after the worker filter it
        # has exactly one distinct value.
        "worker_name",
        "status",
        "start_time",
        "end_time",
        "machine",
    ],
    "pai_sensor_table": [
        "job_name",
        "task_name",
        "worker_name",
        "machine",
        "gpu_name",
        "cpu_usage",
        "gpu_wrk_util",
        "avg_mem",
        "max_mem",
        "read",
        "write",
        "read_count",
        "write_count",
    ],
    "pai_machine_metric": [
        "worker_name",
        "machine",
        "start_time",
        "end_time",
        "machine_cpu_iowait",
        "machine_cpu_usr",
        "machine_gpu",
        "machine_load_1",
        "machine_num_worker",
        "machine_cpu",
    ],
}

#: Applied AT CONVERSION TIME (DATA_FLOW.md section 2 step 3). Each one is a
#: measured correctness requirement, not an optimisation:
#:   task_name='worker'  -- parameter servers are not workers; mixing them
#:                          manufactures stragglers out of a role difference
#:   cap_gpu > 0         -- CPU-only machines exist and would pollute every
#:                          co-location statistic
#:   gpu_wrk_util > 0    -- zeros are common and poison medians
FILTERS: dict[str, str | None] = {
    "pai_task_table": "task_name = 'worker'",
    "pai_instance_table": "task_name = 'worker' AND worker_name IS NOT NULL",
    "pai_sensor_table": "task_name = 'worker' AND gpu_wrk_util > 0 AND worker_name IS NOT NULL",
    "pai_machine_metric": "worker_name IS NOT NULL",
    # machine_spec is NOT filtered here, deliberately. It is 1,897 rows / 73 KB,
    # so there is nothing to gain -- and filtering it at conversion destroys the
    # ability to tell two very different things apart later:
    #   * an instance on a CPU-only machine  -> correctly EXCLUDED by cap_gpu>0
    #   * an instance whose machine is absent -> a real orphan, must be zero
    # With the filter baked in, both look identical (no spec row) and the M-08
    # zero-orphan assertion becomes unfalsifiable. cap_gpu>0 is applied in the
    # `attribution` view instead.
    "pai_machine_spec": None,
}


@dataclass
class ConversionResult:
    table: str
    rows: int
    bytes_out: int
    elapsed_s: float


def header_columns(pai_dir: Path, table: str) -> list[str]:
    """Column names for a headerless CSV, from its sibling `.header` file."""
    path = pai_dir / f"{table}.header"
    if not path.exists():
        raise FileNotFoundError(
            f"{path} not found. The main-trace CSVs have NO header row; their column "
            "names live in these files and cannot be inferred."
        )
    return path.read_text(encoding="utf-8").strip().split(",")


def parquet_dir(settings: Settings | None = None) -> Path:
    s = settings or get_settings()
    return s.data_dir / PARQUET_SUBDIR


def convert_table(
    table: str, settings: Settings | None = None, overwrite: bool = False
) -> ConversionResult:
    """Convert one CSV to filtered, column-pruned, zstd Parquet.

    ONE TIME. Nothing at runtime should ever read these CSVs again -- the
    instance table alone is 1.9 GB.
    """
    s = settings or get_settings()
    out_dir = parquet_dir(s)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{table}.parquet"

    if out.exists() and not overwrite:
        return ConversionResult(table, -1, out.stat().st_size, 0.0)

    src = s.pai_dir / f"{table}.csv"
    if not src.exists():
        raise FileNotFoundError(f"{src} not found")

    names = header_columns(s.pai_dir, table)
    selected = ", ".join(NEEDED_COLUMNS[table])
    where = FILTERS.get(table)

    started = time.perf_counter()
    con = duckdb.connect()
    try:
        con.execute(
            f"COPY (SELECT {selected} "
            f"FROM read_csv_auto('{src.as_posix()}', header=false, names={names}) "
            f"{f'WHERE {where}' if where else ''}) "
            f"TO '{out.as_posix()}' (FORMAT parquet, COMPRESSION zstd)"
        )
        rows = con.execute(f"SELECT count(*) FROM read_parquet('{out.as_posix()}')").fetchone()
    finally:
        con.close()

    result = ConversionResult(
        table=table,
        rows=int(rows[0]) if rows else 0,
        bytes_out=out.stat().st_size,
        elapsed_s=round(time.perf_counter() - started, 1),
    )
    log.info(
        "pai.converted",
        table=table,
        rows=result.rows,
        mb=round(result.bytes_out / 1e6, 1),
        elapsed_s=result.elapsed_s,
        filter=where,
    )
    return result


def convert_all(
    settings: Settings | None = None, overwrite: bool = False
) -> list[ConversionResult]:
    """Smallest first, so a schema mistake surfaces in seconds not minutes."""
    order = (
        "pai_machine_spec",
        "pai_task_table",
        "pai_machine_metric",
        "pai_sensor_table",
        "pai_instance_table",
    )
    return [convert_table(t, settings, overwrite) for t in order]


def parquet_ready(settings: Settings | None = None) -> bool:
    d = parquet_dir(settings)
    return all((d / f"{t}.parquet").exists() for t in TABLES)


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="One-time Substrate B CSV -> Parquet")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    total = 0
    for r in convert_all(overwrite=args.overwrite):
        total += r.bytes_out
        status = "cached" if r.rows < 0 else f"{r.rows:,} rows"
        print(f"  {r.table:24s} {status:>16}  {r.bytes_out / 1e6:7.1f} MB  {r.elapsed_s:6.1f}s")
    print(f"  {'TOTAL':24s} {'':>16}  {total / 1e6:7.1f} MB")


if __name__ == "__main__":
    main()
