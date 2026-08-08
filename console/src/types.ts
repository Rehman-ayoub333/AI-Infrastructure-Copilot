// Mirrors src/copilot/models.py. Keep in sync -- that file is the contract.

export type EventType =
  | "sample"
  | "anomaly"
  | "diagnosis"
  | "cost"
  | "runbook"
  | "scenario_start"
  | "scenario_end"
  | "ground_truth"
  | "phase"
  | "error";

export interface Envelope {
  type: EventType;
  ts: number;
  payload: Record<string, unknown>;
}

export interface Anomaly {
  anomaly_id: string;
  detected_ts: number;
  onset_ts: number | null;
  detector: string;
  /**
   * The DETECTOR's classification of WHAT happened. Distinct from the agent's
   * fault_class, which is WHY. This one is measured and deterministic, and is
   * what bench/labels.py scores against; it is never "none" when an anomaly
   * exists. It belongs in the headline slot -- see DiagnosisPanel.
   */
  anomaly_class: "silent" | "loud";
  job_id: string;
  suspect_node: string | null;
  suspect_device: string | null;
  suspect_rank: number | null;
  metric: string;
  score: number;
  severity: "info" | "warning" | "critical";
  summary: string;
  context: Record<string, number | string>;
}

export interface Evidence {
  step: number;
  tool: string;
  query: Record<string, unknown>;
  finding: string;
  supports_hypothesis: boolean;
}

export interface Diagnosis {
  diagnosis_id: string;
  anomaly_id: string;
  created_ts: number;
  fault_class: string;
  culprit_node: string | null;
  culprit_device: string | null;
  culprit_rank: number | null;
  confidence: number;
  explanation: string;
  evidence: Evidence[];
  alternatives_considered: string[];
  used_fallback: boolean;
}

/**
 * THE METER READS IN GPU-HOURS. The dollar fields are an optional overlay and
 * are null unless the operator configured a price together with its source --
 * no GPU-hour price is cited anywhere in this project, and a plausible-looking
 * number with no provenance multiplies every figure on screen.
 *
 * Render the `*_gpu_hours` fields as the headline. Render the dollar row ONLY
 * when `burn_rate_usd_per_min !== null`, and show `price_source` beside it.
 */
export interface CostImpact {
  anomaly_id: string;
  /** Cohort size. The whole job pays -- synchronous collectives. */
  gpu_count: number;
  degradation_factor: number;

  // measured, always present
  burn_rate_gpu_hours_per_min: number;
  elapsed_waste_gpu_hours: number;
  projected_waste_gpu_hours: number;

  // optional overlay, only with a cited price
  usd_per_gpu_hour: number | null;
  price_source: string | null;
  burn_rate_usd_per_min: number | null;
  elapsed_waste_usd: number | null;
  projected_waste_usd: number | null;

  /** If true the UI MUST visually distinguish this from a measured figure. */
  estimated: boolean;
}

/**
 * Run-phase transitions and BASELINE progress.
 *
 * The baseline phase is a DEMO ASSET, not a loading state. Render
 * `label` verbatim ("ESTABLISHING BASELINE - 4/10") and `progress` as a bar.
 * The presenter narrates this segment: it is what explains why the detector
 * stays silent on a worker that has always been slow.
 */
export interface PhaseEvent {
  phase:
    | "idle"
    | "loading"
    | "baseline"
    | "detecting"
    | "diagnosing"
    | "reporting"
    | "complete";
  windows_done: number;
  windows_required: number;
  /** 0..1. Zero when the phase has no window count (diagnosing, reporting). */
  progress: number;
  label: string;
  /**
   * Per-worker baseline divergence, percent, keyed by rank as a STRING.
   * Present ONLY on the baseline->detecting transition. Feeds BaselinePanel.
   * Workers that never established a baseline are absent, not zero.
   */
  baselines?: Record<string, number>;
  /**
   * Longest consecutive run over BOTH gates, per worker, keyed by rank as a
   * string. Emitted on every closed window during `detecting`.
   *
   * This is the persistence half of D-22, and BaselinePanel is unusable without
   * it: delta ALONE argues against the detection on job_1, where rank 1 has a
   * larger delta than rank 0 and was correctly not flagged.
   */
  runs?: Record<string, number>;
  /** Consecutive windows required to fire. The denominator in "3/3". */
  runs_required?: number;
}

export interface RemediationStep {
  order: number;
  action: string;
  command: string | null;
  rationale: string;
  risk: "low" | "medium" | "high";
  automatable: boolean;
}

export interface Runbook {
  runbook_id: string;
  diagnosis_id: string;
  created_ts: number;
  title: string;
  steps: RemediationStep[];
  estimated_recovery_min: number;
  /** Same unit as CostImpact -- see the note there on why this is not dollars. */
  estimated_savings_gpu_hours: number;
  estimated_savings_usd: number | null;
}

/**
 * `ground_truth` payload. Mirrors RunOrchestrator._ground_truth.
 *
 * `derived` and `derivation_method` are NOT decoration. This dataset has no
 * hand-annotated incidents; every label is derived by a stated method. A
 * ground-truth badge that did not say so would be the exact overclaim the rest
 * of the project avoids.
 */
export interface GroundTruth {
  job_id: string;
  matched: boolean;
  incident_id?: string;
  onset_ts?: number;
  detected_ts?: number;
  time_to_detect_s?: number;
  culprit_rank?: number | null;
  culprit_correct?: boolean;
  derived?: boolean;
  derivation_method?: string;
}

/** `scenario_start` payload. */
export interface ScenarioStart {
  run_id: string;
  job_id: string;
  gpu_count: number;
  duration_s: number;
  start_ts: number;
  speed: number;
  seed: number;
  /** "live" | "recorded" | ... — shown, never branched on. */
  diagnosis_source: string;
  baseline_windows: number;
}

/** One node inside a batched `sample` payload. */
export interface SampleNode {
  node_id: string;
  rank: number;
  value: number;
  status: "nominal" | "warn" | "critical" | "confirmed";
}

/** `sample` payload — batched per ~100ms tick. NEVER enters the store. */
export interface SampleBatch {
  tick_ts: number;
  cohort_median: number;
  suspect_rank: number | null;
  suspect_value: number | null;
  nodes: SampleNode[];
}
