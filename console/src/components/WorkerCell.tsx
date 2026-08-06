/**
 * WorkerCell — one worker in the cohort.
 *
 * Canonical name. Supersedes NodeCell.tsx (tombstone): these are workers
 * (ranks) in a training job, not machines.
 *
 * TODO F-05: implement.
 */

export type WorkerStatus = "nominal" | "warn" | "critical" | "confirmed";

export interface WorkerCellProps {
  rank: number;
  status: WorkerStatus;
  /** Current divergence % from cohort median, for the tooltip. */
  divergencePct: number | null;
  /** True while a LOUD transient is active -- rendered as a flash, not a ring. */
  transient?: boolean;
}

/**
 * Implementation notes:
 *
 * - Pure, memoised. Must not hold state.
 * - 4px radius, aspect-square, fill = semantic colour for status.
 * - Ring on non-nominal: 2px, offset 2px. The RING is the non-colour signal,
 *   so this stays legible for colour-blind viewers and on a bad projector.
 * - LOUD transient: brief opacity flash, NO persistent ring. Visually distinct
 *   from a SILENT straggler by design.
 * - Rank label inside the cell, mono, fg-tertiary.
 * - Transition fill + ring at --duration-panel, expo-out. Only transform and
 *   opacity; never width/height.
 */
export function WorkerCell(_props: WorkerCellProps) {
  throw new Error("F-05");
}
