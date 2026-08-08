/**
 * The single store. Zustand.
 *
 * ONE entry point: applyEvent(envelope). Every WebSocket message goes through
 * it. Nothing else mutates state. This is what makes the choreography reliable —
 * panels cannot disagree about where the demo is.
 *
 * See docs/FRONTEND_DESIGN.md section 4 (canonical; the older FRONTEND.md shape
 * with `nodes`/`scenario` is superseded).
 *
 * ══════════════════════════════════════════════════════════════════════════
 * `sample` NEVER REACHES THIS STORE.
 * ══════════════════════════════════════════════════════════════════════════
 * It is deliberately ignored by applyEvent and routed through useSampleBuffer
 * instead. At ~10 batched envelopes/second, putting samples in the store means
 * ~10 full subscriber notifications per second — every panel, including the
 * cost meter — and frames drop during the exact 90 seconds that matter.
 */

import { create } from "zustand";
import type {
  Anomaly,
  CostImpact,
  Diagnosis,
  Envelope,
  Evidence,
  GroundTruth,
  PhaseEvent,
  Runbook,
  ScenarioStart,
} from "./types";
import { ACT, type Act } from "./design/tokens";

export type WorkerStatus = "nominal" | "warn" | "critical" | "confirmed";

export interface WorkerState {
  rank: number;
  status: WorkerStatus;
  /** Latest raw value. Updated at 10 Hz by the grid, not per sample. */
  lastValue: number | null;
  /** Divergence from the cohort median, percent. */
  divergencePct: number | null;
}

export interface Point {
  t: number;
  v: number;
}

export interface StoreState {
  connection: "connecting" | "open" | "closed";
  run: ScenarioStart | null;
  phase: PhaseEvent | null;

  /** Per-worker baseline divergence, from the detector. Drives BaselinePanel. */
  baselines: Record<number, number>;
  /** Per-worker longest qualifying run, and the number required to fire. */
  runs: Record<number, number>;
  runsRequired: number;
  workers: Record<number, WorkerState>;

  anomaly: Anomaly | null;
  diagnosis: Diagnosis | null;
  evidence: Evidence[];
  cost: CostImpact | null;
  runbook: Runbook | null;
  groundTruth: GroundTruth | null;
  /**
   * Set by `scenario_end`. NON-EVENT 3 NEEDS SOMEWHERE TO BE VISIBLE.
   *
   * job_2 running start to finish and detecting nothing is a RESULT, not an
   * empty screen. Without an explicit completion state the console is
   * indistinguishable from one that silently failed to connect, and the
   * presenter has nothing to point at when they say "look what did not
   * happen."
   */
  summary: { anomalies: number; negativeControl: boolean } | null;
  /** Non-fatal stream errors, shown rather than swallowed. */
  error: string | null;

  applyEvent: (e: Envelope) => void;
  setConnection: (c: StoreState["connection"]) => void;
  reset: () => void;
}

const EMPTY: Omit<StoreState, "applyEvent" | "setConnection" | "reset"> = {
  connection: "connecting",
  run: null,
  phase: null,
  baselines: {},
  runs: {},
  runsRequired: 3,
  workers: {},
  anomaly: null,
  diagnosis: null,
  evidence: [],
  cost: null,
  runbook: null,
  groundTruth: null,
  summary: null,
  error: null,
};

export const useStore = create<StoreState>((set) => ({
  ...EMPTY,

  setConnection: (connection) => set({ connection }),
  reset: () => set({ ...EMPTY, connection: "open" }),

  applyEvent: (e) =>
    set((s) => {
      switch (e.type) {
        // SAMPLE IS NOT HANDLED HERE, ON PURPOSE. See the header.
        case "sample":
          return s;

        case "scenario_start": {
          const run = e.payload as unknown as ScenarioStart;
          const workers: Record<number, WorkerState> = {};
          for (let rank = 0; rank < run.gpu_count; rank++) {
            workers[rank] = { rank, status: "nominal", lastValue: null, divergencePct: null };
          }
          return { ...EMPTY, connection: s.connection, run, workers };
        }

        case "phase": {
          const phase = e.payload as unknown as PhaseEvent;
          if (phase.runs !== undefined) {
            const runs: Record<number, number> = {};
            for (const [rank, value] of Object.entries(phase.runs)) {
              runs[Number(rank)] = value;
            }
            return { phase, runs, runsRequired: phase.runs_required ?? s.runsRequired };
          }
          if (phase.baselines === undefined) return { phase };
          // Arrives ONCE, on the baseline -> detecting transition. Keys are
          // strings on the wire; BaselinePanel indexes by numeric rank.
          const baselines: Record<number, number> = {};
          for (const [rank, value] of Object.entries(phase.baselines)) {
            baselines[Number(rank)] = value;
          }
          return { phase, baselines };
        }

        case "anomaly": {
          const anomaly = e.payload as unknown as Anomaly;
          const rank = anomaly.suspect_rank;
          if (rank === null) return { anomaly };
          return {
            anomaly,
            workers: {
              ...s.workers,
              [rank]: { ...s.workers[rank], rank, status: "warn" },
            },
          };
        }

        case "diagnosis": {
          const diagnosis = e.payload as unknown as Diagnosis;
          // Evidence arrives INSIDE the diagnosis payload. The chain is still
          // staggered on render so it reads as the agent working — the data is
          // already complete by then, and pretending otherwise would be
          // non-diegetic motion (DESIGN.md rule 2). The stagger is honest
          // because each entry really was a separate tool call.
          return { diagnosis, evidence: diagnosis.evidence ?? [] };
        }

        case "cost":
          return { cost: e.payload as unknown as CostImpact };

        case "runbook":
          return { runbook: e.payload as unknown as Runbook };

        case "ground_truth": {
          const groundTruth = e.payload as unknown as GroundTruth;
          const rank = groundTruth.culprit_rank;
          if (rank === null || rank === undefined) return { groundTruth };
          return {
            groundTruth,
            workers: {
              ...s.workers,
              [rank]: { ...s.workers[rank], rank, status: "confirmed" },
            },
          };
        }

        case "scenario_end": {
          const p = e.payload as { anomalies?: number; negative_control?: boolean };
          return {
            summary: {
              anomalies: p.anomalies ?? 0,
              negativeControl: p.negative_control === true,
            },
          };
        }

        case "error":
          return { error: String((e.payload as { message?: string }).message ?? "stream error") };

        default:
          // Unknown type: ignore silently. A forward-compatible client is one
          // less thing to break on stage.
          return s;
      }
    }),
}));

/**
 * Derive the current act. NEVER stored — always computed from state, so it
 * cannot drift out of sync with the data that produced it.
 *
 * Ordered most-advanced first: the acts are cumulative, so the LAST condition
 * reached is the current one.
 */
export function selectAct(s: StoreState): Act {
  if (s.groundTruth !== null) return ACT.CONFIRMATION;
  if (s.runbook !== null) return ACT.ACTION;
  if (s.diagnosis !== null && s.cost !== null) return ACT.IMPACT;
  if (s.evidence.length > 0) return ACT.REASONING;
  if (s.anomaly !== null) return ACT.DETECTION;
  return ACT.NOMINAL;
}

/**
 * Narrow selectors. Components MUST subscribe narrowly — CostMeter must not
 * re-render when the phase ticks. Each of these returns a primitive or a stable
 * reference so zustand's default equality check does the right thing.
 */
export const selectors = {
  act: selectAct,
  connection: (s: StoreState) => s.connection,
  phase: (s: StoreState) => s.phase,
  baselines: (s: StoreState) => s.baselines,
  runs: (s: StoreState) => s.runs,
  runsRequired: (s: StoreState) => s.runsRequired,
  workers: (s: StoreState) => s.workers,
  anomaly: (s: StoreState) => s.anomaly,
  diagnosis: (s: StoreState) => s.diagnosis,
  evidence: (s: StoreState) => s.evidence,
  cost: (s: StoreState) => s.cost,
  runbook: (s: StoreState) => s.runbook,
  groundTruth: (s: StoreState) => s.groundTruth,
  summary: (s: StoreState) => s.summary,
  suspectRank: (s: StoreState) => s.anomaly?.suspect_rank ?? null,
  jobId: (s: StoreState) => s.run?.job_id ?? null,
  /** "live" | "recorded". Rendered in the status bar — stated, not hidden. */
  diagnosisSource: (s: StoreState) => s.run?.diagnosis_source ?? null,
};
