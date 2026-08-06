"""Assemble causal context for a suspect instance — M-08.

TODO T-19: implement.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from copilot.store import Store


class Peer(BaseModel):
    worker_name: str
    job_name: str
    gpu_name: str | None = None
    gpu_wrk_util: float | None = None
    overlap_s: float = Field(description="Seconds of lifetime overlap with the suspect")


class AttributionContext(BaseModel):
    """Everything the agent needs to reason about WHY.

    Every field here maps to a real column -- see DATA_ANALYSIS.md section 3.
    """

    worker_name: str
    machine: str
    gpu_name: str | None

    # --- the causal signals -------------------------------------------------
    colocated_workers: float = Field(description="machine_metric.machine_num_worker")
    machine_load_1: float = Field(description="machine_metric.machine_load_1")
    machine_cpu_iowait: float = Field(description="machine_metric.machine_cpu_iowait")
    machine_gpu_pct: float = Field(description="machine_metric.machine_gpu")

    # --- plan vs actual -----------------------------------------------------
    plan_gpu_pct: float | None = Field(description="task.plan_gpu; <100 => GPU sharing")
    gpu_wrk_util_pct: float | None = Field(description="sensor.gpu_wrk_util")

    # --- hardware -----------------------------------------------------------
    gpu_type: str = Field(description="machine_spec.gpu_type; MISC = K40m/K80/M60")
    cap_gpu: int

    # --- peers --------------------------------------------------------------
    colocated_peers: list[Peer] = Field(default_factory=list)
    gpu_sharing_peers: list[Peer] = Field(default_factory=list)

    # --- provenance ---------------------------------------------------------
    provenance: str = Field(
        default="tier_b_cluster_context",
        description="NEVER remove. The console renders a chip from this and the "
        "agent prompt keys off it.",
    )
    caveat: str = Field(
        default="Same cluster, different jobs. NOT linked to the Substrate A worker.",
    )


class AttributionBuilder:
    def __init__(self, store: Store) -> None:
        self.store = store

    def build(self, worker_name: str) -> AttributionContext:
        """Assemble context for one instance.

        Workflow:
          1. instance -> machine  (pai_instance_table)
          2. join sensor          ON worker_name  -> gpu_name, gpu_wrk_util
          3. join machine_metric  ON worker_name  -> num_worker, load_1, iowait
          4. join machine_spec    ON machine      -> gpu_type, cap_gpu
          5. colocated_peers      = same machine, overlapping [start,end)
          6. gpu_sharing_peers    = same machine AND same gpu_name

        NEVER join on `inst_id` -- it is a JOB id and will silently fan out.
        Filter cap_gpu > 0 and gpu_wrk_util > 0 (both are common and poison
        statistics). Assert zero orphan worker_names.
        """
        raise NotImplementedError("T-19")

    def cohort_outliers(self, job_name: str, task_name: str) -> list[dict]:
        """Instance-duration outliers within one task cohort.

        This is Substrate B's detection signal: for a task with inst_num >= 4
        and task_name == 'worker', instances in synchronous training should
        finish at similar times. Reuse the SAME median/MAD + delta algorithm as
        detect/ -- do not write a second implementation.

        Note: one duration per instance means NO time series, so no onset and
        no time-to-detect on this substrate. It contributes scale and
        attribution accuracy only.
        """
        raise NotImplementedError("T-20")
