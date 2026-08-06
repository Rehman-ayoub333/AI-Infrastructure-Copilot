/**
 * Calibrated confidence, as an arc.
 *
 * TODO F-15: implement.
 */

export interface ConfidenceArcProps {
  /** 0..1 */
  value: number;
  size?: number;
}

/**
 * Implementation notes:
 *
 * - An ARC, not a bar. Bars read as progress ("62% done"); an arc reads as a
 *   gauge ("62% sure"). Small distinction, meaningful on stage.
 * - Inline SVG, stroke-dasharray. Animate the dash offset on mount at
 *   --duration-reveal.
 * - Value in `metric-lg` mono at the centre. 0dp. NEVER round up — a 78 shown
 *   as 80 is a small lie in a project whose entire pitch is measurement.
 * - Below 50%: render in `agent` cyan with a `LOW CONFIDENCE` label rather than
 *   hiding or de-emphasising it. Visible calibration is a feature — it is the
 *   answer to "what if the agent is wrong?", and it is a much stronger answer
 *   than a hidden weakness.
 * - Track arc in `hairline`, value arc in the current act accent.
 */
export function ConfidenceArc(_props: ConfidenceArcProps) {
  throw new Error("F-15");
}
