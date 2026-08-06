/**
 * The single store. Zustand.
 *
 * ONE entry point: applyEvent(envelope). Every WebSocket message goes through
 * it. Nothing else mutates state. This is what makes the choreography reliable —
 * panels cannot disagree about where the demo is.
 *
 * See docs/FRONTEND.md section 3.
 *
 * TODO F-03: implement.
 */

import type {
  Anomaly,
  CostImpact,
  Diagnosis,
  Envelope,
  Evidence,
  Runbook,
} from "./types";
import type { Act } from "./design/tokens";

export type NodeStatus = "nominal" | "warn" | "critical" | "confirmed";

export interface NodeState {
  nodeId: string;
  rank: number | null;
  status: NodeStatus;
  lastValue: number | null;
}

export interface Point {
  t: number;
  v: number;
}

export interface GroundTruth {
  match: boolean;
  faultClass: string;
  culpritNode: string;
  timeToDetectS: number;
}

export interface StoreState {
  connection: "connecting" | "open" | "closed";
  scenario: { name: string; gpuCount: number; startedAt: number } | null;

  nodes: Record<string, NodeState>;
  /** Capped at CHART_MAX_POINTS by useSampleBuffer BEFORE reaching the store. */
  series: { cohort: Point[]; suspect: Point[] };

  anomaly: Anomaly | null;
  diagnosis: Diagnosis | null;
  evidence: Evidence[];
  cost: CostImpact | null;
  runbook: Runbook | null;
  groundTruth: GroundTruth | null;

  applyEvent: (e: Envelope) => void;
  reset: () => void;
}

/**
 * Derive the current act. NEVER stored — always computed from state, so it
 * cannot drift out of sync with the data that produced it.
 *
 *   5 CONFIRMATION  groundTruth !== null
 *   4 ACTION        runbook !== null
 *   3 IMPACT        diagnosis !== null && cost !== null
 *   2 REASONING     evidence.length > 0
 *   1 DETECTION     anomaly !== null
 *   0 NOMINAL       otherwise
 */
export function selectAct(s: StoreState): Act {
  throw new Error("F-03");
}

/**
 * Selector helpers. Components MUST subscribe narrowly — CostMeter must not
 * re-render when a telemetry sample arrives. Assume this gets got wrong once;
 * profile before the demo.
 */
export const selectors = {
  act: selectAct,
  // TODO F-03: suspectNodeId, cohortStats, latestEvidence, ...
};

export const useStore = (): StoreState => {
  throw new Error("F-03: create with zustand's create<StoreState>()");
};
