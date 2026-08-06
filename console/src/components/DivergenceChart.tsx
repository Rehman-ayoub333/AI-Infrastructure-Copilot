/**
 * The money visual: the suspect rank pulling away from the cohort median.
 *
 * This chart is the entire technical argument rendered as a picture. A judge
 * who understands nothing else will understand two lines separating.
 *
 * TODO F-13: implement.
 */

import type { Point } from "../store";

export interface DivergenceChartProps {
  /** Cohort median. Always present. Rendered in fg-tertiary. */
  cohort: Point[];
  /**
   * Suspect rank. EMPTY until an anomaly exists — the line appearing is part of
   * the Act 1 beat, so do not render a flat placeholder.
   */
  suspect: Point[];
  /** Drives line colour: warn in act 1-2, critical from act 3. */
  accent: string;
}

/**
 * Implementation notes:
 *
 * - Recharts LineChart. Two Lines. `isAnimationActive={false}` — Recharts'
 *   built-in animation fights the streaming updates and causes visible stutter.
 *   The motion you want comes from the data, not the library.
 * - NEVER receives more than CHART_MAX_POINTS (300). useSampleBuffer guarantees
 *   this. If you find yourself wanting to raise the cap, fix the buffer instead.
 * - Shade the area BETWEEN the two lines once they diverge. That delta band is
 *   the visual representation of wasted money, and it maps directly onto the
 *   cost meter beside it. Low opacity (~12%) in the accent colour.
 * - No legend, no gridlines, no axis borders. One hairline baseline. Axis ticks
 *   in `micro` mono, fg-tertiary.
 * - Y axis must NOT auto-scale to the visible data — a 4% divergence looks
 *   enormous if the axis zooms in, and a knowledgeable judge will call it out
 *   as misleading. Fix the domain around the cohort median with generous
 *   padding, and let the divergence look exactly as small as it is. The point
 *   is that a 4% gap is BOTH invisible to thresholds AND worth $312/min.
 *   That tension is the pitch. Do not inflate it.
 * - Annotate the onset with a vertical hairline once known.
 */
export function DivergenceChart(_props: DivergenceChartProps) {
  throw new Error("F-13");
}
