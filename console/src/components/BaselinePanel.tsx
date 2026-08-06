/**
 * BaselinePanel — each worker's OWN baseline vs its current divergence.
 *
 * THIS PANEL IS ON THE NEVER-CUT LIST (roadmap F-06).
 *
 * Without it, the central algorithmic insight (D-22) is invisible and has to be
 * explained in words. With it, the explanation is on screen:
 *
 *   job_2 worker 5   baseline +9.1%   now +8.3%   delta -0.8pp   → NOT flagged
 *   job_1 worker 0   baseline +1.5%   now +10.5%  delta +9.0pp   → FLAGGED
 *
 * A judge sees immediately why we stay quiet about the worker that has always
 * been slow. That is the segment that separates this from a threshold tool.
 *
 * TODO F-06: implement.
 */

export interface BaselinePanelProps {
  /** Per-worker baseline divergence %, established during the BASELINE phase. */
  baselines: Record<number, number>;
  /** Current divergence % per worker. */
  current: Record<number, number>;
  /** "baseline" while establishing, then "detecting". */
  phase: "baseline" | "detecting" | "diagnosing" | "complete";
  /** Windows collected so far / required, for the baseline progress readout. */
  baselineProgress: { collected: number; required: number };
}

/**
 * Implementation notes:
 *
 * - BASELINE phase: render "ESTABLISHING BASELINE — 4/10 windows" prominently.
 *   The presenter narrates this; it must be readable at 10 m. This is a demo
 *   asset, not a loading state.
 * - DETECTING phase: one row per worker —
 *       worker | baseline % | current % | delta pp | [bar]
 * - RENDER ALL WORKERS, including un-flagged ones. The un-flagged rows ARE the
 *   point. Filtering to flagged workers destroys the entire argument.
 * - Delta bar diverging from a centre line: right = worse than own baseline,
 *   left = better. Colour by act accent only when delta exceeds the threshold.
 * - Mark the delta threshold (5 pp) with a hairline so "crossed it / didn't"
 *   is visual, not arithmetic.
 * - Mono, tabular numerals. Rows sorted by delta descending so the flagged
 *   worker rises to the top naturally.
 */
export function BaselinePanel(_props: BaselinePanelProps) {
  throw new Error("F-06");
}
