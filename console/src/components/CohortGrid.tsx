/**
 * CohortGrid — the 10 workers of one training job.
 *
 * Canonical name. Supersedes FleetGrid.tsx (which is now a tombstone): this is
 * a cohort of workers in one job, not a fleet of machines.
 *
 * TEN cells, not 64. Real cohort size from job_N_norm.csv.
 *
 * TODO F-05: implement.
 */

export interface CohortGridProps {
  /** Cohort size. 10 for the mini-batch jobs. Derive from the run. */
  workerCount?: number;
}

/**
 * Implementation notes:
 *
 * - Layout: single row of 10, or 5x2. NOT 8x8.
 * - Render the worker id inside each cell (mono, fg-tertiary). With ten cells
 *   there is room, and having "worker 0" named on screen is what lets the
 *   presenter point at it.
 * - Throttle repaints to FLEET_UPDATE_HZ (10Hz). Ten cells at 60Hz is waste.
 * - Act 0: all nominal, `.breathe` on the CONTAINER (one animation, not ten).
 * - Act 1: worker 0 -> warn + 2px ring. NOTHING ELSE CHANGES.
 * - Worker 6's LOUD transient renders differently from worker 0's SILENT
 *   straggler -- brief flash, no persistent ring. The demo depends on a judge
 *   seeing two anomalies presented as different KINDS of thing.
 * - Worker 1's single-window spike at t=501 must produce NO cell change. That
 *   non-event is the visual proof persistence scoring works; the presenter
 *   calls it out explicitly.
 * - Act 5: worker 0's ring -> confirmed emerald, matching GroundTruthBadge.
 */
export function CohortGrid(_props: CohortGridProps) {
  throw new Error("F-05");
}
