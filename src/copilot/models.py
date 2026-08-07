"""THE DATA CONTRACT.

Every shape that crosses a module boundary is defined here and nowhere else.
If you are about to pass a dict with ad-hoc keys between modules, stop and add a model.

Conventions:
  - All timestamps are epoch seconds, float, UTC. Never naive datetimes.
  - All durations are milliseconds unless the field name says otherwise.
  - All money is USD.
  - Any value that is inferred rather than measured carries an `estimated` flag,
    and the UI is required to surface it.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

# --------------------------------------------------------------------------- enums


class Metric(StrEnum):
    """Controlled metric vocabulary.

    EVERY METRIC HERE IS BACKED BY A REAL COLUMN IN THE ALIBABA GPU TRACE v2020.
    See docs/DATA_ANALYSIS.md section 3 for the column-by-column mapping.

    Do not add a metric unless you can name the source column. The previous
    version of this enum contained temperature, ECC, NVLink, PCIe and collective
    latency -- none of which exist anywhere in the trace. Claiming to diagnose
    them would be an overclaim in front of an audience likely to know this
    dataset (it is the NSDI '22 trace).

    Dataset adapters MUST map into these names.
    """

    # --- Tier A: mini-batch-time (per-iteration time series) -----------------
    # source: mini-batch-time/job_N_norm.csv :: batch_time_norm
    # NOTE: normalised 0-1000, NOT milliseconds. Ratios and CoV are valid;
    # absolute durations are not.
    ITERATION_TIME_NORM = "iteration_time_norm"
    # source: mini-batch-time/coefficient_variation.csv (sigma/mu across workers)
    COHORT_COV = "cohort_cov"

    # --- Tier B: pai_sensor_table (per-instance lifetime aggregates) ---------
    GPU_UTIL_PCT = "gpu_util_pct"  # sensor.gpu_wrk_util
    CPU_USAGE_PCT = "cpu_usage_pct"  # sensor.cpu_usage
    GPU_MEM_GB = "gpu_mem_gb"  # sensor.max_gpu_wrk_mem
    MEM_GB = "mem_gb"  # sensor.max_mem
    NET_READ_BYTES = "net_read_bytes"  # sensor.read
    NET_WRITE_BYTES = "net_write_bytes"  # sensor.write

    # --- Tier B: pai_machine_metric (machine-level, the causal signals) ------
    # machine_metric.machine_num_worker -- the single most valuable causal
    # column in the trace. Co-location is what makes attribution possible.
    COLOCATED_WORKERS = "colocated_workers"
    MACHINE_LOAD_1 = "machine_load_1"
    MACHINE_CPU_IOWAIT = "machine_cpu_iowait"
    MACHINE_GPU_PCT = "machine_gpu_pct"

    # --- Tier B: pai_task_table (requested, for plan-vs-actual) --------------
    PLAN_GPU_PCT = "plan_gpu_pct"  # task.plan_gpu (<100 => GPU sharing)
    PLAN_CPU_PCT = "plan_cpu_pct"  # task.plan_cpu

    # --- Derived -------------------------------------------------------------
    INSTANCE_DURATION_S = "instance_duration_s"  # instance.end_time - start_time


class FaultClass(StrEnum):
    """Controlled fault vocabulary.

    EVERY CLASS HERE IS EVIDENCED BY NAMED COLUMNS. See docs/DATA_ANALYSIS.md
    section 5 for the evidence table.

    Removed in the data-analysis pass: THERMAL_THROTTLE, ECC_STORM, NVLINK_FAULT
    (no temperature, ECC, or NVLink column exists in the trace) and
    NIC_DEGRADATION (only lifetime byte totals -- no latency, no per-link data,
    so it cannot be honestly claimed).

    Keep this list small; a long tail makes the benchmark unscoreable.
    """

    NONE = "none"

    # A worker diverging from its cohort. Evidence: batch_time_norm spread,
    # or instance-duration spread within a task. THE headline class.
    SILENT_STRAGGLER = "silent_straggler"

    # The host is oversubscribed. Evidence: machine_num_worker, machine_load_1,
    # machine_cpu. This is what makes real root-cause attribution possible.
    COLOCATION_INTERFERENCE = "colocation_interference"

    # Fractional GPU allocation contending with a co-tenant on the same device.
    # Evidence: plan_gpu < 100 plus peers sharing machine + gpu_name.
    GPU_SHARE_CONTENTION = "gpu_share_contention"

    # I/O bound rather than compute bound. Evidence: machine_cpu_iowait,
    # read_count / write_count.
    IO_STARVATION = "io_starvation"

    # Reserved far more than it uses. Evidence: plan_gpu vs gpu_wrk_util,
    # plan_mem vs max_mem. Directly monetisable.
    RESOURCE_MISMATCH = "resource_mismatch"

    # Scheduled onto an older GPU generation. Evidence: machine_spec.gpu_type
    # == MISC (K40m/K80/M60) vs V100/T4 on comparable tasks.
    HARDWARE_HETEROGENEITY = "hardware_heterogeneity"

    # Terminal outcome. Evidence: status == 'Failed'. Outcome, not cause --
    # never present this as a diagnosis on its own.
    JOB_FAILURE = "job_failure"

    UNKNOWN = "unknown"


class Severity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class AnomalyClass(StrEnum):
    """How an anomaly presents. Measured distinction, not a taxonomy exercise.

    The benchmark reports these SEPARATELY and concedes LOUD to the baseline --
    a conceded class is what makes the rest of the result credible.
    See VALIDATION_REPORT.md section 6.2.

    Defined up here (rather than beside IncidentLabel) because `Anomaly` carries
    it: the detector decides the class at emission time, and the benchmark needs
    to split its scores on the same field the detector set.
    """

    #: Sustained moderate divergence. job_1 worker 0: ~+10% for ~2500s.
    #: NO static threshold isolates it (VALIDATION_REPORT.md section 6.5).
    #: Found by delta-from-own-baseline + persistence. We win here.
    SILENT = "silent"

    #: Sharp transient. job_1 worker 6: >1.5x cohort median for ~70s.
    #: Any threshold catches this. We detect it too, and we say so.
    LOUD = "loud"


class RiskLevel(StrEnum):
    """How dangerous a remediation step is. Only LOW + automatable steps are
    eligible for the guarded execute path."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


# --------------------------------------------------------------------------- telemetry


class TelemetrySample(BaseModel):
    """One metric reading from one device at one instant.

    This is the atom of the entire system. Everything upstream normalizes into it;
    everything downstream consumes it.
    """

    model_config = ConfigDict(frozen=True)

    ts: float = Field(description="Epoch seconds, UTC")
    node_id: str = Field(description="Physical host identifier, e.g. 'gpu-0031'")
    device_id: str | None = Field(
        default=None, description="Accelerator on that host, e.g. 'gpu-3'"
    )
    rank: int | None = Field(default=None, description="Distributed rank; None if not applicable")
    job_id: str = Field(description="Owning job")
    metric: Metric
    value: float = Field(description="Unit depends on metric -- see Metric enum")


class Window(BaseModel):
    """A time slice of telemetry handed to detectors.

    Detectors receive a Window, never raw database access. This keeps them pure
    and trivially testable.
    """

    start_ts: float
    end_ts: float
    job_id: str
    samples: list[TelemetrySample]

    @property
    def duration_s(self) -> float:
        return self.end_ts - self.start_ts

    def by_metric(self, metric: Metric) -> list[TelemetrySample]:
        return [s for s in self.samples if s.metric == metric]

    def ranks(self) -> set[int]:
        return {s.rank for s in self.samples if s.rank is not None}


# --------------------------------------------------------------------------- detection


class Anomaly(BaseModel):
    """Emitted by a statistical detector. NOT produced by an LLM.

    An Anomaly says 'something is off here, with this magnitude'. It deliberately
    does NOT claim a root cause -- that is the diagnosis agent's job.
    """

    anomaly_id: str
    detected_ts: float = Field(description="When we noticed it")
    onset_ts: float | None = Field(
        default=None,
        description="Our best estimate of when it actually began. Time-to-detect is "
        "measured as detected_ts - onset_ts.",
    )
    detector: str = Field(description="Which detector fired, e.g. 'straggler'")
    anomaly_class: AnomalyClass = Field(
        description="SILENT or LOUD. Set by the detector at emission time, not "
        "inferred later. The benchmark splits its scores on this field, and we "
        "concede the LOUD class to the threshold baseline on stage."
    )
    job_id: str
    suspect_node: str | None = None
    suspect_device: str | None = None
    suspect_rank: int | None = None
    metric: Metric
    score: float = Field(description="Normalized 0-1. Higher = more anomalous.", ge=0.0, le=1.0)
    severity: Severity
    summary: str = Field(description="One line, human readable, no LLM involved")
    context: dict[str, Any] = Field(
        default_factory=dict,
        description="Detector-specific numbers the agent may find useful, e.g. cohort median",
    )


# --------------------------------------------------------------------------- attribution

#: The two strings that stop cross-substrate overclaim. RISK_ANALYSIS R-05 is the
#: highest residual risk in the project, and these are enforcement layer 1 of 4
#: (the others: the agent system prompt, the console provenance chip, and the
#: presenter's rehearsed language).
TIER_B_PROVENANCE = "tier_b_cluster_context"
TIER_B_CAVEAT = (
    "Same cluster, different jobs. Substrate A and Substrate B share NO join key, "
    "so this is plausible cause observed in the same cluster -- never the cause of "
    "a Substrate A worker's problem. Say 'consistent with', never 'because'."
)


class Peer(BaseModel):
    """Another instance sharing a machine with the suspect."""

    worker_name: str
    job_name: str
    gpu_name: str | None = None
    gpu_wrk_util: float | None = None
    overlap_s: float = Field(description="Seconds of lifetime overlap with the suspect")


class AttributionContext(BaseModel):
    """Everything the agent needs to reason about WHY.

    Every field maps to a real column -- see DATA_ANALYSIS.md section 3.

    Lives in the contract rather than in attribution/context.py because it
    crosses into agent/, economics/ and remediate/ (M-01: nothing may import a
    shape from anywhere else).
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
    gpu_type: str = Field(
        description="machine_spec.gpu_type -- the ACTUAL hardware the instance ran on. "
        "MEASURED: never null across all 1,897 machines, so this is always known."
    )
    gpu_type_requested: str | None = Field(
        default=None,
        description="task.gpu_type -- what the USER asked for, and a different fact "
        "from what they got. MEASURED null on 217,738 of 1,261,050 tasks (16.6%; "
        "2.3% within the inst_num>=4 worker cohort). Null means NO TYPE WAS "
        "REQUESTED, which is information -- the scheduler was free to place the job "
        "anywhere. It is never defaulted or back-filled from gpu_type: doing so "
        "would invent a user intent that was not expressed, and would silently "
        "destroy the plan-vs-actual comparison this field exists for.",
    )
    cap_gpu: int

    # --- peers --------------------------------------------------------------
    colocated_peers: list[Peer] = Field(default_factory=list)
    gpu_sharing_peers: list[Peer] = Field(default_factory=list)

    # --- provenance ---------------------------------------------------------
    provenance: str = Field(
        default=TIER_B_PROVENANCE,
        description="NEVER remove. The console renders a chip from this and the "
        "agent prompt keys off it.",
    )
    caveat: str = Field(default=TIER_B_CAVEAT)


# --------------------------------------------------------------------------- diagnosis


class Evidence(BaseModel):
    """One step in the agent's reasoning chain.

    This is a DEMO ASSET, not a debug artifact. It is rendered live in the console
    and it is the thing that proves this is an agent rather than a prompt. Populate
    it carefully.
    """

    step: int
    tool: str = Field(description="Tool the agent called, e.g. 'compare_ranks'")
    query: dict[str, Any] = Field(description="Arguments it passed")
    finding: str = Field(description="What the agent concluded from the result")
    supports_hypothesis: bool = Field(
        description="Did this evidence support or contradict the working hypothesis? "
        "Contradicting evidence is more persuasive to show than confirming evidence."
    )


class Diagnosis(BaseModel):
    """The agent's conclusion about an Anomaly."""

    diagnosis_id: str
    anomaly_id: str
    created_ts: float
    fault_class: FaultClass
    culprit_node: str | None = None
    culprit_device: str | None = None
    culprit_rank: int | None = None
    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="Calibrated. An overconfident wrong answer loses the room; a "
        "well-calibrated wrong answer survives it.",
    )
    explanation: str = Field(description="Two to three sentences an on-call engineer can act on")
    evidence: list[Evidence] = Field(default_factory=list)
    alternatives_considered: list[str] = Field(
        default_factory=list,
        description="Hypotheses the agent ruled out, and why. Judges love this.",
    )
    used_fallback: bool = Field(
        default=False, description="True if produced by the offline rule-based path"
    )


# --------------------------------------------------------------------------- economics


class CostImpact(BaseModel):
    """Wasted capacity. Computed from measured degradation -- never hardcoded.

    THE PRIMARY UNIT IS GPU-HOURS, NOT DOLLARS.

    Dollars were the original design and the original mistake. A dollar figure is
    the product of wasted GPU-hours -- which we MEASURE -- and a price per
    GPU-hour, which we do not have. `DATA_ANALYSIS.md` B-07 has carried "price:
    still a placeholder; cite one" since the beginning and no source was ever
    cited. Rule 0 says a number without a source does not ship, and that rule
    does not get an exception for the number the demo most wants to be big.

    GPU-hours are fully derived from the trace: cohort size x duration x measured
    degradation. Nothing is assumed, so nothing needs an asterisk, and an
    infrastructure audience reads GPU-hours natively -- they can apply their own
    price, which is more useful to them than ours would have been anyway.

    The dollar fields remain as an OPTIONAL overlay for an operator who has a
    real price for their own fleet. They are None unless `usd_per_gpu_hour` is
    configured WITH a source (config.py refuses one without the other), and any
    run that populates them is `estimated=True` by construction.
    """

    anomaly_id: str
    gpu_count: int = Field(description="Cohort size. The WHOLE job pays -- see burn_rate.")
    degradation_factor: float = Field(
        ge=0.0,
        le=1.0,
        description="Fraction of throughput lost. 0.04 = 4% slower. MEASURED from telemetry.",
    )

    # ---- measured, always present -------------------------------------------
    burn_rate_gpu_hours_per_min: float = Field(
        description="GPU-hours burned per wall-clock minute, right now. "
        "gpu_count * degradation_factor / 60."
    )
    elapsed_waste_gpu_hours: float = Field(description="Wasted since onset_ts")
    projected_waste_gpu_hours: float = Field(
        description="Additional loss if undetected until the next checkpoint"
    )

    # ---- optional overlay, only with a cited price ---------------------------
    usd_per_gpu_hour: float | None = Field(
        default=None, description="None unless the operator configured a price WITH a source."
    )
    price_source: str | None = Field(
        default=None, description="Where the price came from. Rendered next to any dollar figure."
    )
    burn_rate_usd_per_min: float | None = None
    elapsed_waste_usd: float | None = None
    projected_waste_usd: float | None = None

    estimated: bool = Field(
        default=False,
        description="True if any input was assumed rather than measured. The UI MUST show this.",
    )

    @property
    def has_dollars(self) -> bool:
        """The console renders the dollar row only when this is True."""
        return self.burn_rate_usd_per_min is not None


# --------------------------------------------------------------------------- remediation


class RemediationStep(BaseModel):
    order: int
    action: str = Field(description="Imperative, specific, e.g. 'Cordon node gpu-0031'")
    command: str | None = Field(default=None, description="Copy-pasteable shell command")
    rationale: str
    risk: RiskLevel
    automatable: bool = Field(
        description="Eligible for the guarded execute path. Only LOW risk steps should be True."
    )


class Runbook(BaseModel):
    runbook_id: str
    diagnosis_id: str
    created_ts: float
    title: str
    steps: list[RemediationStep]
    estimated_recovery_min: float
    estimated_savings_gpu_hours: float = Field(
        description="What acting now avoids. Same unit as CostImpact -- see the note there "
        "on why this is not dollars."
    )
    estimated_savings_usd: float | None = Field(
        default=None, description="Only when a cited price is configured."
    )


# --------------------------------------------------------------------------- ground truth


class IncidentLabel(BaseModel):
    """Ground truth for the benchmark.

    This dataset has NO hand-annotated incidents. Every label is DERIVED from
    published data by a stated method and cross-checked against the dataset
    authors' own descriptions. `derived` and `derivation_method` are mandatory
    so that nothing downstream can present these as hand-annotated -- that
    overclaim is the fastest way to lose the room.

    Getting `onset_ts` right is the difference between a benchmark and a claim:
    time-to-detect is measured against it, so a late onset flatters us.
    """

    incident_id: str
    source: str = Field(description="e.g. 'minibatch:job_1', 'cov:job_37', 'pai'")
    onset_ts: float = Field(
        description="First window of the sustained run (SILENT) or the spiking "
        "sample (LOUD). Seconds -- the time axis is wall-clock (D-19)."
    )
    detect_deadline_ts: float = Field(description="onset_ts + acceptable detection window")
    anomaly_class: AnomalyClass
    fault_class: FaultClass
    culprit_rank: int | None = Field(default=None, description="Tier A: the worker id")
    culprit_node: str | None = Field(default=None, description="Tier B: machine")
    culprit_device: str | None = Field(default=None, description="Tier B: gpu_name")

    derived: bool = Field(
        description="MANDATORY -- no default, on purpose (M-01). Always True for this "
        "dataset: no hand-annotated labels exist. Requiring it at every "
        "construction site means nobody can produce a label without stating "
        "its provenance, and nothing downstream can quietly present derived "
        "labels as hand-annotated ground truth."
    )
    derivation_method: str = Field(
        description="Reproducible description, e.g. 'divergence >8%% sustained >=3 "
        "consecutive 120s windows; onset = first window of run'."
    )
    agrees_with_published: bool | None = Field(
        default=None,
        description="Cross-check against the dataset README's prose. None if the "
        "README says nothing. Disagreements are LOGGED, never silently dropped.",
    )


class Scenario(BaseModel):
    """A replayable situation: telemetry plus its ground truth."""

    name: str
    description: str
    duration_s: float
    gpu_count: int
    labels: list[IncidentLabel] = Field(
        default_factory=list, description="Empty for the 'healthy' scenario -- which is the point"
    )


# --------------------------------------------------------------------------- benchmark


class DetectionResult(BaseModel):
    """How one system did on one labeled incident."""

    incident_id: str
    system: str = Field(description="'copilot' or 'baseline'")
    detected: bool
    time_to_detect_s: float | None = Field(
        default=None, description="detected_ts - onset_ts. None if never detected."
    )
    correct_culprit: bool = Field(default=False)
    correct_fault_class: bool = Field(default=False)


class BenchmarkReport(BaseModel):
    run_ts: float
    dataset: str
    incident_count: int
    results: list[DetectionResult]

    def summary_for(self, system: str) -> dict[str, float]:
        """Detection rate, median time-to-detect, culprit accuracy for one system.

        Implemented in bench/report.py -- kept off the model to avoid importing
        statistics machinery into the contract.
        """
        raise NotImplementedError("T-15: implement in bench/report.py")


# --------------------------------------------------------------------------- transport


class EventType(StrEnum):
    SAMPLE = "sample"
    ANOMALY = "anomaly"
    DIAGNOSIS = "diagnosis"
    COST = "cost"
    RUNBOOK = "runbook"
    SCENARIO_START = "scenario_start"
    SCENARIO_END = "scenario_end"
    GROUND_TRUTH = "ground_truth"
    ERROR = "error"

    #: Run-phase transitions and BASELINE progress. Added at T-31.
    #:
    #: The baseline phase is a DEMO ASSET, not a loading state. The console
    #: renders "ESTABLISHING BASELINE - 4/10" from this, and the presenter
    #: narrates it: "it is learning what normal looks like for each worker --
    #: that is why it will not page you about the one that has always been
    #: slow." A mechanism the audience can watch is worth more than one they
    #: have to be told about, and this is the segment that explains the single
    #: most counter-intuitive thing the detector does.
    PHASE = "phase"


class Envelope(BaseModel):
    """The ONE WebSocket message shape. The console switches on `type`.

    Do not add a second envelope format. Do not add a second socket.
    """

    type: EventType
    ts: float
    payload: dict[str, Any]
