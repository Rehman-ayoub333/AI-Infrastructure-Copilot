/**
 * One remediation step.
 *
 * TODO F-20: implement.
 */

import type { RemediationStep } from "../types";

export interface RunbookStepProps {
  step: RemediationStep;
  index: number;
}

/**
 * Layout:
 *
 *   1  Cordon node gpu-0031                        [LOW] [auto]
 *      $ kubectl cordon gpu-0031                        ⧉
 *      Stops the scheduler placing new work on the faulty node.
 *
 * - Order number in mono, fg-tertiary.
 * - Action in `body-lg`, fg-primary. Imperative and specific — if a step reads
 *   "investigate the affected node", the backend generated a bad runbook and
 *   that is a T-23 bug, not a styling problem.
 * - Command in mono `body` on `elevated` background, 4px radius, with a copy
 *   affordance. Must contain the ACTUAL device id.
 * - Rationale in `body`, fg-secondary.
 * - Risk chip: LOW = fg-tertiary, MEDIUM = warn, HIGH = critical. Text label,
 *   not just colour.
 * - `automatable` chip only on LOW risk steps. If you ever see it on a MEDIUM
 *   or HIGH step, that is a backend contract violation — surface it loudly in
 *   dev rather than rendering it quietly.
 * - Stagger animation is owned by the parent, not here.
 */
export function RunbookStep(_props: RunbookStepProps) {
  throw new Error("F-20");
}
