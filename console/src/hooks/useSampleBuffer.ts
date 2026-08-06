/**
 * Downsampling ring buffer. THE performance defence.
 *
 * At 60x replay with 64 GPUs and ~6 metrics the backend produces thousands of
 * samples per second. Pushing those into React state naively drops frames
 * during the exact 90 seconds that matter.
 *
 * This hook guarantees the chart never sees more than CHART_MAX_POINTS (300).
 * New samples are BUCKETED INTO existing slots, not appended. Memory is
 * constant regardless of run length.
 *
 * This is why Recharts is sufficient and uPlot/Tremor are unnecessary — the
 * problem is solved in the data layer, not the chart layer. See
 * docs/FRONTEND.md section 5.
 *
 * TODO F-04: implement.
 */

import type { Point } from "../store";

export interface SampleBuffer {
  cohort: Point[];
  suspect: Point[];
  push: (t: number, cohortValue: number, suspectValue: number | null) => void;
  clear: () => void;
}

/**
 * Implementation notes:
 *
 * - Fixed-size Float64Array pair, write index wraps modulo capacity.
 * - When the incoming rate exceeds capacity over the visible window, average
 *   into the current bucket rather than overwriting. Averaging preserves the
 *   divergence shape; last-write-wins makes it look noisy and jittery, which
 *   undermines the whole visual argument.
 * - Return a STABLE array reference between renders. Allocating a fresh array
 *   every push defeats Recharts' memoisation and you lose the frames you were
 *   trying to save.
 * - `suspectValue` is null before an anomaly exists. Render only the cohort
 *   line until then — the suspect line APPEARING is part of the Act 1 beat.
 */
export function useSampleBuffer(capacity?: number): SampleBuffer {
  throw new Error("F-04");
}
