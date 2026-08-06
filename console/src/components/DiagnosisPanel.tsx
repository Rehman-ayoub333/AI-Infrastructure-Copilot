/**
 * The verdict.
 *
 * TODO F-14: implement.
 */

import type { Diagnosis } from "../types";

export interface DiagnosisPanelProps {
  diagnosis: Diagnosis | null;
  /** True while the agent is mid-loop — border goes `agent` cyan. */
  reasoning: boolean;
}

/**
 * Implementation notes:
 *
 * - Act 0/1: dim `MONITORING` state. Do not render an empty box; render a
 *   deliberate resting state, in fg-tertiary.
 * - Act 2: panel border transitions to `agent` cyan and stays there while
 *   evidence streams. Delegate the evidence rendering to <EvidenceChain>;
 *   this component owns the verdict only.
 * - Act 3+: fault class in `metric` size, culprit device in mono beside it,
 *   ConfidenceArc to the right, explanation in `body-lg` below.
 * - `used_fallback === true` must be VISIBLE — a small `OFFLINE` chip. Hiding
 *   it would be dishonest, and a judge who spots it hidden will discount
 *   everything else on screen.
 * - Render `alternatives_considered` beneath, in fg-secondary, prefixed "ruled
 *   out:". Judges consistently find ruled-out hypotheses more persuasive than
 *   the conclusion itself — it is the clearest evidence of actual reasoning.
 */
export function DiagnosisPanel(_props: DiagnosisPanelProps) {
  throw new Error("F-14");
}
