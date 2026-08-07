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
