"""Tier B adapter — the main PAI trace. Attribution context, NOT detection.

This trace contains NO time-series telemetry: pai_sensor_table and
pai_machine_metric are per-instance LIFETIME AGGREGATES, one row per instance.
Do not attempt to build a time series from them. See DATA_ANALYSIS.md section 1.

What it IS good for: attributing a suspect to a machine, and explaining WHY --
co-location, GPU sharing, I/O pressure, hardware generation.

TODO T-20: implement.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator

#: MVP subset only. See DATA_SOURCES.md for what we deliberately drop.
NEEDED_COLUMNS = {
    "pai_machine_spec": ["machine", "gpu_type", "cap_cpu", "cap_mem", "cap_gpu"],
    "pai_task_table": [
        "job_name",
        "task_name",
        "inst_num",
        "status",
        "start_time",
        "end_time",
        "plan_gpu",
        "gpu_type",
    ],
    "pai_instance_table": [
        "job_name",
        "task_name",
        "worker_name",
        "status",
        "start_time",
        "end_time",
        "machine",
    ],
    "pai_sensor_table": [
        "worker_name",
        "machine",
        "gpu_name",
        "gpu_wrk_util",
        "cpu_usage",
        "max_gpu_wrk_mem",
        "read",
        "write",
    ],
    "pai_machine_metric": [
        "worker_name",
        "machine",
        "start_time",
        "end_time",
        "machine_num_worker",
        "machine_cpu_iowait",
        "machine_load_1",
        "machine_gpu",
    ],
}


class PaiAdapter:
    """Loads and joins the main trace.

    FIVE GOTCHAS, every one of which will bite (DATA_SOURCES.md):

    1. NO HEADER ROW. Column names live in the separate .header files.
       Use header=None / header=false with explicit names. (mini-batch-time
       files DO have headers -- do not share a loader.)
    2. `inst_id` is a JOB id, NOT an instance id. The real instance key is
       `worker_name`. Joining on inst_id silently fans out.
    3. Filter cap_gpu > 0 -- the trace contains CPU-only machines
       (confirmed: rows with gpu_type='CPU', cap_gpu=0).
    4. Filter gpu_wrk_util = 0 before cohort statistics -- zeros are common
       (confirmed in the head sample) and will poison the median.
    5. Filter task_name == 'worker' -- a parameter server and a worker are not
       comparable, and mixing them manufactures fake stragglers.

    Stream via DuckDB. Never pd.read_csv a multi-GB file.
    """

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir

    def header_columns(self, table: str) -> list[str]:
        """Read column names from `<table>.header`."""
        raise NotImplementedError("T-20")

    def attribution_view(self) -> object:
        """instance ⋈ sensor ⋈ machine_metric ⋈ spec, one row per worker_name.

        Join keys: worker_name (instance->sensor, instance->machine_metric),
        machine (->spec).

        Assert zero orphan worker_names after the join. A silent orphan drop
        biases every co-location statistic downstream.
        """
        raise NotImplementedError("T-21")

    def colocated(self, machine: str, start_ts: float, end_ts: float) -> Iterator[dict]:
        """Instances on `machine` with lifetimes overlapping [start_ts, end_ts)."""
        raise NotImplementedError("T-22")

    def gpu_sharing_peers(self, machine: str, gpu_name: str) -> Iterator[dict]:
        """Instances sharing the same physical GPU (machine + gpu_name)."""
        raise NotImplementedError("T-22")
