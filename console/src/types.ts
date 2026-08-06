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

export interface CostImpact {
  anomaly_id: string;
  gpu_count: number;
  usd_per_gpu_hour: number;
  degradation_factor: number;
  burn_rate_usd_per_min: number;
  elapsed_waste_usd: number;
  projected_waste_usd: number;
  /** If true the UI MUST visually distinguish this from a measured figure. */
  estimated: boolean;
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
  estimated_savings_usd: number;
}
