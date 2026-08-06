"""The agent's read-only tools — T-22.

Eight tools. Three read Substrate A (the job under diagnosis), five read
Substrate B (cluster context). Every result is an envelope; nothing raises.

WHY THE SUBSTRATE B TOOLS DO NOT TAKE A RANK
--------------------------------------------
The obvious signature would be `get_machine_context(rank=0)`. It is impossible.
Substrate A has no machine column and no key into Substrate B, so there is no
function from "job_1 worker 0" to a machine. A tool that accepted a rank and
returned a machine would be fabricating the single link the whole architecture
says does not exist (SYSTEM_DESIGN section 2).

So they take an optional Substrate B `worker_name`, and with no argument they
return CLUSTER-LEVEL aggregates: what machines hosting slow instances look like
in this cluster, generally. That is genuinely useful for hypothesis formation and
it is the honest scope -- plausible cause observed in the same cluster, never the
cause of this worker's problem.

Every Substrate B result carries `provenance` and `caveat`. That is enforcement
layer 1 of 4 for RISK_ANALYSIS R-05.

TOKEN BUDGET: ~800 tokens per result. Everything downsamples, aggregates and
rounds. An agent that spends its context on raw rows is useless, and the console
cannot render a 50-row dump anyway.
"""

from __future__ import annotations

import statistics
from typing import Any

import structlog

from copilot.attribution.context import AttributionBuilder
from copilot.config import Settings, get_settings
from copilot.models import TIER_B_CAVEAT, TIER_B_PROVENANCE, Metric
from copilot.store import Store

log = structlog.get_logger(__name__)

#: Hard cap on series points returned by a timeline tool. 300 points is already
#: more than a chart renders and more than a model needs to see a trend.
MAX_SERIES_POINTS = 40

SUBSTRATE_A_TOOLS = ("compare_workers", "get_worker_timeline", "get_worker_baseline")
SUBSTRATE_B_TOOLS = (
    "get_machine_context",
    "get_colocated_instances",
    "get_gpu_sharing",
    "get_resource_plan_vs_actual",
    "get_machine_spec",
)


def _ok(substrate: str, data: dict[str, Any]) -> dict[str, Any]:
    envelope: dict[str, Any] = {"ok": True, "substrate": substrate, "data": data}
    if substrate == "B":
        envelope["provenance"] = TIER_B_PROVENANCE
        envelope["caveat"] = TIER_B_CAVEAT
    return envelope


def _err(message: str) -> dict[str, Any]:
    """Errors RETURN, never raise. The model recovers and tries something else
    instead of the diagnosis dying mid-demo."""
    return {"ok": False, "error": message}


class ToolRegistry:
    """Owns tool schemas and dispatch. Read-only by construction (S3): there is
    no write tool, so the agent cannot change anything even if asked to."""

    def __init__(
        self,
        store: Store,
        job_id: str,
        baselines: dict[int, float | None] | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.store = store
        self.job_id = job_id
        self.baselines = baselines or {}
        self.settings = settings or get_settings()
        self._attribution: AttributionBuilder | None = None
        # Ask the OPEN connection, not the filesystem. attribution_ready() opens
        # the database file, which is correct for preflight but was reopening a
        # 4.8M-row file on every registry construction -- once per anomaly in
        # production, and 39 times in the agent test suite.
        self._tier_b = store.has_attribution()
        if self._tier_b:
            self._attribution = AttributionBuilder(store, self.settings)

    @property
    def tier_b_available(self) -> bool:
        return self._tier_b

    # ------------------------------------------------------------- schemas

    def schemas(self) -> list[dict[str, Any]]:
        """Anthropic tool definitions.

        Substrate B tools are omitted entirely when attribution has not been
        built, rather than offered and then failing. A tool the model can see is
        a tool it will call.
        """
        rank = {"type": "integer", "description": "Worker rank (0-9)"}
        tools: list[dict[str, Any]] = [
            {
                "name": "get_worker_baseline",
                "description": (
                    "THE DISCRIMINATING TOOL. Returns this worker's OWN baseline "
                    "divergence, its current divergence, and the delta between them. "
                    "Answers the question that separates a real straggler from a worker "
                    "that has always been slower than its peers: did it CHANGE, or was "
                    "it always like this? Call this early."
                ),
                "input_schema": {
                    "type": "object",
                    "properties": {"rank": rank},
                    "required": ["rank"],
                },
            },
            {
                "name": "compare_workers",
                "description": (
                    "Per-worker median and divergence from the cohort median over the "
                    "run. Shows whether the suspect is an outlier or the whole cohort "
                    "shifted together."
                ),
                "input_schema": {"type": "object", "properties": {}},
            },
            {
                "name": "get_worker_timeline",
                "description": (
                    "Downsampled series of one worker against the cohort median. "
                    "Distinguishes a PERSISTENT degradation from a TRANSIENT spike."
                ),
                "input_schema": {
                    "type": "object",
                    "properties": {"rank": rank},
                    "required": ["rank"],
                },
            },
        ]

        if not self._tier_b:
            return tools

        worker_name = {
            "type": "string",
            "description": (
                "OPTIONAL Substrate B instance id. Omit to get cluster-level "
                "context. There is NO mapping from a Substrate A rank to a "
                "worker_name -- do not invent one."
            ),
        }
        for name, description in (
            (
                "get_machine_context",
                "Host pressure on Substrate B: co-located worker count, load_1, "
                "cpu_iowait, machine_gpu. Discriminates an oversubscribed host from a "
                "device-local fault.",
            ),
            (
                "get_colocated_instances",
                "Instances sharing a machine with overlapping lifetimes. Discriminates "
                "whether a co-tenant is plausibly responsible.",
            ),
            (
                "get_gpu_sharing",
                "Instances sharing the same machine AND the same physical GPU. "
                "Discriminates GPU-share contention from host-level interference.",
            ),
            (
                "get_resource_plan_vs_actual",
                "Requested plan_gpu against observed gpu_wrk_util. Surfaces resource "
                "mismatch and reclaimable capacity.",
            ),
            (
                "get_machine_spec",
                "Hardware generation: gpu_type (MISC = K40m/K80/M60) and cap_gpu. "
                "Discriminates hardware heterogeneity from a transient condition.",
            ),
        ):
            tools.append(
                {
                    "name": name,
                    "description": description
                    + " SUBSTRATE B: same cluster, different jobs. Not linked to the "
                    "anomaly under diagnosis.",
                    "input_schema": {
                        "type": "object",
                        "properties": {"worker_name": worker_name},
                    },
                }
            )
        return tools

    # ------------------------------------------------------------ dispatch

    def execute(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        """Run a tool. NEVER raises -- every failure becomes {"ok": false}."""
        try:
            handler = getattr(self, f"_tool_{name}", None)
            if handler is None:
                return _err(f"unknown tool {name!r}")
            if name in SUBSTRATE_B_TOOLS and not self._tier_b:
                return _err(
                    "Substrate B attribution is not built on this machine. "
                    "Reason from the Substrate A tools only."
                )
            return handler(**args)
        except TypeError as e:
            return _err(f"bad arguments for {name}: {e}")
        except Exception as e:
            log.warning("agent.tool_failed", tool=name, error=str(e))
            return _err(f"{type(e).__name__}: {e}")

    # ------------------------------------------------------ substrate A

    def _rank_medians(self) -> dict[int, float]:
        rows = self.store.raw(
            "SELECT rank, median(value) FROM samples "
            "WHERE job_id = ? AND metric = ? AND rank IS NOT NULL GROUP BY rank ORDER BY rank",
            [self.job_id, str(Metric.ITERATION_TIME_NORM)],
        )
        return {int(r[0]): float(r[1]) for r in rows}

    def _tool_get_worker_baseline(self, rank: int) -> dict[str, Any]:
        baseline = self.baselines.get(int(rank))
        medians = self._rank_medians()
        if not medians or int(rank) not in medians:
            return _err(f"rank {rank} not present in this job")

        cohort = statistics.median(medians.values())
        current = (medians[int(rank)] - cohort) / cohort * 100.0 if cohort else 0.0
        data: dict[str, Any] = {
            "rank": int(rank),
            "current_divergence_pct": round(current, 2),
            "baseline_divergence_pct": None if baseline is None else round(baseline, 2),
            "delta_pp": None if baseline is None else round(current - baseline, 2),
            "delta_threshold_pp": self.settings.straggler_delta_pct,
        }
        if baseline is None:
            data["note"] = "baseline not established (job shorter than the baseline window)"
            return _ok("A", data)

        # This is a RUN-WIDE level comparison, and it is only half the rule.
        # The detector also requires the delta to hold for
        # straggler_persistence_windows CONSECUTIVE windows.
        #
        # MEASURED on a live run: this tool previously reported "changed from
        # its own baseline" for job_1 ranks 1 AND 2 -- both of which the
        # detector correctly ignored, because neither sustained it. The model
        # was being handed a verdict that contradicted the detector's, and it
        # went and checked two extra workers on the strength of it.
        over_delta = current - baseline > self.settings.straggler_delta_pct
        data["exceeds_delta_threshold"] = over_delta
        data["persistence_windows_required"] = self.settings.straggler_persistence_windows
        data["interpretation"] = (
            (
                "run-wide delta exceeds the trigger. This is NOT by itself a detection: "
                "the detector also requires the delta to hold for "
                f"{self.settings.straggler_persistence_windows} consecutive windows. Many "
                "healthy workers cross this line briefly. Check the anomaly you were given "
                "for which workers actually sustained it."
            )
            if over_delta
            else "stable relative to its own baseline -- slow, perhaps, but not degrading"
        )
        return _ok("A", data)

    def _tool_compare_workers(self) -> dict[str, Any]:
        medians = self._rank_medians()
        if not medians:
            return _err("no samples for this job")
        cohort = statistics.median(medians.values())
        return _ok(
            "A",
            {
                "cohort_median": round(cohort, 1),
                "workers": [
                    {
                        "rank": rank,
                        "median": round(value, 1),
                        "divergence_pct": round((value - cohort) / cohort * 100.0, 2)
                        if cohort
                        else 0.0,
                    }
                    for rank, value in sorted(medians.items())
                ],
            },
        )

    def _tool_get_worker_timeline(self, rank: int) -> dict[str, Any]:
        rows = self.store.raw(
            "SELECT ts, value FROM samples WHERE job_id = ? AND metric = ? AND rank = ? "
            "ORDER BY ts",
            [self.job_id, str(Metric.ITERATION_TIME_NORM), int(rank)],
        )
        if not rows:
            return _err(f"rank {rank} not present in this job")

        cohort_rows = self.store.raw(
            "SELECT ts, median(value) FROM samples WHERE job_id = ? AND metric = ? "
            "GROUP BY ts ORDER BY ts",
            [self.job_id, str(Metric.ITERATION_TIME_NORM)],
        )
        cohort = {float(r[0]): float(r[1]) for r in cohort_rows}

        # Downsample to stay inside the token budget. The model needs the shape,
        # not 300 points.
        step = max(1, len(rows) // MAX_SERIES_POINTS)
        series = [
            {
                "ts": round(float(ts), 0),
                "value": round(float(value), 0),
                "cohort_median": round(cohort.get(float(ts), 0.0), 0),
                "divergence_pct": round(
                    (float(value) - cohort[float(ts)]) / cohort[float(ts)] * 100.0, 1
                )
                if cohort.get(float(ts))
                else None,
            }
            for ts, value in rows[::step]
        ]
        return _ok(
            "A",
            {
                "rank": int(rank),
                "n_samples": len(rows),
                "downsampled_to": len(series),
                "series": series,
            },
        )

    # ------------------------------------------------------ substrate B

    def _cluster_context(self) -> dict[str, Any]:
        """Cluster-level aggregates, used when no worker_name is supplied.

        This is the honest answer to "what does host pressure look like here?"
        without inventing a link to the Substrate A worker.
        """
        row = self.store.raw(
            "SELECT median(machine_num_worker), median(machine_load_1), "
            "       median(machine_cpu_iowait), median(machine_gpu), count(*) "
            "FROM attribution WHERE machine_num_worker IS NOT NULL"
        )
        if not row or row[0][4] == 0:
            return {}
        num_worker, load_1, iowait, machine_gpu, n = row[0]
        return {
            "scope": "cluster-wide medians (no worker_name supplied)",
            "instances_sampled": int(n),
            "median_colocated_workers": round(float(num_worker or 0), 2),
            "median_load_1": round(float(load_1 or 0), 2),
            "median_cpu_iowait": round(float(iowait or 0), 4),
            "median_machine_gpu_pct": round(float(machine_gpu or 0), 2),
        }

    def _tool_get_machine_context(self, worker_name: str | None = None) -> dict[str, Any]:
        if worker_name is None:
            return _ok("B", self._cluster_context())
        assert self._attribution is not None
        ctx = self._attribution.build(worker_name)
        return _ok(
            "B",
            {
                "worker_name": ctx.worker_name,
                "machine": ctx.machine,
                "colocated_workers": round(ctx.colocated_workers, 2),
                "machine_load_1": round(ctx.machine_load_1, 2),
                "machine_cpu_iowait": round(ctx.machine_cpu_iowait, 4),
                "machine_gpu_pct": round(ctx.machine_gpu_pct, 2),
            },
        )

    def _tool_get_colocated_instances(self, worker_name: str | None = None) -> dict[str, Any]:
        if worker_name is None:
            row = self.store.raw(
                "SELECT median(machine_num_worker), max(machine_num_worker) "
                "FROM attribution WHERE machine_num_worker IS NOT NULL"
            )
            return _ok(
                "B",
                {
                    "scope": "cluster-wide (no worker_name supplied)",
                    "median_colocated_workers": round(float(row[0][0] or 0), 2),
                    "max_colocated_workers": round(float(row[0][1] or 0), 2),
                },
            )
        assert self._attribution is not None
        ctx = self._attribution.build(worker_name)
        return _ok(
            "B",
            {
                "worker_name": ctx.worker_name,
                "machine": ctx.machine,
                "colocated_workers": round(ctx.colocated_workers, 2),
                "peers": [
                    {
                        "worker_name": p.worker_name[:16],
                        "job_name": p.job_name[:16],
                        "overlap_s": round(p.overlap_s, 0),
                        "gpu_wrk_util": None
                        if p.gpu_wrk_util is None
                        else round(p.gpu_wrk_util, 1),
                    }
                    for p in ctx.colocated_peers[:8]
                ],
            },
        )

    def _tool_get_gpu_sharing(self, worker_name: str | None = None) -> dict[str, Any]:
        if worker_name is None:
            row = self.store.raw(
                "SELECT count(*) FROM attribution WHERE plan_gpu IS NOT NULL AND plan_gpu < 100"
            )
            total = self.store.raw("SELECT count(*) FROM attribution WHERE plan_gpu IS NOT NULL")
            return _ok(
                "B",
                {
                    "scope": "cluster-wide (no worker_name supplied)",
                    "instances_requesting_fractional_gpu": int(row[0][0]),
                    "instances_with_a_plan": int(total[0][0]),
                    "note": "plan_gpu < 100 means the instance requested a fraction of a GPU",
                },
            )
        assert self._attribution is not None
        ctx = self._attribution.build(worker_name)
        return _ok(
            "B",
            {
                "worker_name": ctx.worker_name,
                "gpu_name": ctx.gpu_name,
                "sharing_peers": [
                    {
                        "worker_name": p.worker_name[:16],
                        "gpu_wrk_util": None
                        if p.gpu_wrk_util is None
                        else round(p.gpu_wrk_util, 1),
                        "overlap_s": round(p.overlap_s, 0),
                    }
                    for p in ctx.gpu_sharing_peers[:8]
                ],
            },
        )

    def _tool_get_resource_plan_vs_actual(self, worker_name: str | None = None) -> dict[str, Any]:
        if worker_name is None:
            row = self.store.raw(
                "SELECT median(plan_gpu), median(gpu_wrk_util) FROM attribution "
                "WHERE plan_gpu IS NOT NULL AND gpu_wrk_util IS NOT NULL"
            )
            return _ok(
                "B",
                {
                    "scope": "cluster-wide medians (no worker_name supplied)",
                    "median_plan_gpu_pct": round(float(row[0][0] or 0), 1),
                    "median_gpu_wrk_util_pct": round(float(row[0][1] or 0), 1),
                },
            )
        assert self._attribution is not None
        ctx = self._attribution.build(worker_name)
        return _ok(
            "B",
            {
                "worker_name": ctx.worker_name,
                "plan_gpu_pct": ctx.plan_gpu_pct,
                "gpu_wrk_util_pct": (
                    None if ctx.gpu_wrk_util_pct is None else round(ctx.gpu_wrk_util_pct, 1)
                ),
                "gpu_type_requested": ctx.gpu_type_requested,
                "note": (
                    "gpu_type_requested null means no type was requested, which is "
                    "information rather than missing data"
                ),
            },
        )

    def _tool_get_machine_spec(self, worker_name: str | None = None) -> dict[str, Any]:
        if worker_name is None:
            rows = self.store.raw(
                "SELECT gpu_type, count(*) FROM machine_spec WHERE cap_gpu > 0 "
                "GROUP BY gpu_type ORDER BY 2 DESC"
            )
            return _ok(
                "B",
                {
                    "scope": "cluster-wide (no worker_name supplied)",
                    "gpu_type_mix": {str(r[0]): int(r[1]) for r in rows},
                    "note": "MISC = older generations (K40m/K80/M60)",
                },
            )
        assert self._attribution is not None
        ctx = self._attribution.build(worker_name)
        return _ok(
            "B",
            {
                "worker_name": ctx.worker_name,
                "machine": ctx.machine,
                "gpu_type": ctx.gpu_type,
                "cap_gpu": ctx.cap_gpu,
                "is_older_generation": ctx.gpu_type == "MISC",
            },
        )
