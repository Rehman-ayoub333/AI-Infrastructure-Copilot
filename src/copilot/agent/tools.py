"""Telemetry query tools for the diagnosis agent.

REBUILT against real columns. Every tool below returns data that exists in the
Alibaba GPU Trace v2020 -- see docs/DATA_ANALYSIS.md section 3 for the mapping.

These are what make it an AGENT rather than a prompt: the model does not receive
a pre-baked summary, it decides what to look at, fetches it, and reasons about
what came back. The console renders every call.

TOKEN BUDGET MATTERS. Return compact JSON. Downsample, aggregate, round.

TODO T-24: implement.
"""

from __future__ import annotations

from typing import Any

from copilot.store import Store

TOOL_SCHEMAS: list[dict[str, Any]] = [
    # ---------------------------------------------------------- Tier A
    {
        "name": "compare_workers",
        "description": (
            "Compare all workers in the job on mini-batch time over a time range. "
            "Returns per-worker median and divergence from the cohort median. Use "
            "first, to confirm the suspect is genuinely an outlier rather than the "
            "whole cohort shifting."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "start_ts": {"type": "number", "description": "seconds from job start"},
                "end_ts": {"type": "number"},
            },
            "required": ["start_ts", "end_ts"],
        },
    },
    {
        "name": "get_worker_timeline",
        "description": (
            "Mini-batch time series for one worker versus the cohort median. Use to "
            "establish WHEN divergence began and whether it is persistent or a "
            "transient spike -- that distinction determines the fault class."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "worker": {"type": "integer"},
                "start_ts": {"type": "number"},
                "end_ts": {"type": "number"},
            },
            "required": ["worker"],
        },
    },
    # ---------------------------------------------------------- Tier B
    {
        "name": "get_machine_context",
        "description": (
            "Machine-level metrics for the host: colocated worker count, 1-min load "
            "average, CPU iowait, machine-wide GPU utilisation. Use to test whether "
            "the HOST is oversubscribed rather than the worker being faulty. High "
            "colocated_workers with elevated load is interference, not a device fault."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"machine": {"type": "string"}},
            "required": ["machine"],
        },
    },
    {
        "name": "get_colocated_instances",
        "description": (
            "Other instances running on the same machine with overlapping lifetimes. "
            "Use to identify a specific noisy neighbour. If co-tenants are also "
            "degraded, the machine is the culprit; if only ours is, it is not."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "machine": {"type": "string"},
                "start_ts": {"type": "number"},
                "end_ts": {"type": "number"},
            },
            "required": ["machine"],
        },
    },
    {
        "name": "get_gpu_sharing",
        "description": (
            "Instances sharing the same physical GPU (same machine AND same gpu_name). "
            "Fractional allocation (plan_gpu < 100) means the GPU is shared. Use to "
            "distinguish GPU_SHARE_CONTENTION from host-level COLOCATION_INTERFERENCE."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "machine": {"type": "string"},
                "gpu_name": {"type": "string", "description": "e.g. /dev/nvidia5"},
            },
            "required": ["machine"],
        },
    },
    {
        "name": "get_resource_plan_vs_actual",
        "description": (
            "Requested versus used resources: plan_gpu vs gpu_wrk_util, plan_cpu vs "
            "cpu_usage, plan_mem vs max_mem. Use to detect RESOURCE_MISMATCH and to "
            "quantify reclaimable capacity."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"worker_name": {"type": "string"}},
            "required": ["worker_name"],
        },
    },
    {
        "name": "get_machine_spec",
        "description": (
            "Hardware spec: gpu_type, cap_gpu, cap_cpu, cap_mem. gpu_type 'MISC' means "
            "an older generation (K40m/K80/M60). Use to test HARDWARE_HETEROGENEITY -- "
            "a worker on MISC hardware alongside peers on V100 will be slower for "
            "reasons no remediation on that node can fix."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"machine": {"type": "string"}},
            "required": ["machine"],
        },
    },
]


class ToolExecutor:
    """Dispatches a tool call to the store and returns compact JSON."""

    def __init__(self, store: Store, job_id: str) -> None:
        self.store = store
        self.job_id = job_id

    def execute(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Run one tool call.

        Never raise into the agent loop -- return {"error": "..."} so the model
        can recover and try something else rather than killing the diagnosis
        mid-demo.

        IMPORTANT: Tier A and Tier B share no join key (DECISIONS.md D-16). The
        Tier B tools return context from the SAME CLUSTER, not from the specific
        worker seen in Tier A. Label it that way in the returned JSON --
        `"provenance": "tier_b_cluster_context"` -- so the model does not assert
        a link that does not exist, and so the console can render the caveat.
        """
        raise NotImplementedError("T-24")
