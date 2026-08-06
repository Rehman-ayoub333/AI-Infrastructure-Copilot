/**
 * The number judges repeat to each other afterwards.
 *
 * TODO F-18: implement.
 */

import type { CostImpact } from "../types";

export interface CostMeterProps {
  cost: CostImpact | null;
}

/**
 * Implementation notes:
 *
 * - `hero` (56px) Geist Mono, weight 600, `critical` red, tabular numerals.
 *   Nothing else in the app uses `hero`. That exclusivity is what makes it read
 *   as the headline rather than as one metric among several.
 * - Act 0: "$0.00" in fg-tertiary. Present but unlit — so the transition to red
 *   is a change of state, not an element appearing.
 * - Act 3: useCountUp from 0 to burn_rate over 800ms, then track live.
 * - Odometer digit transitions: each digit slides vertically when it changes,
 *   rather than the whole string re-rendering. Diegetic — it makes the meter
 *   read as a running instrument, not a React state update.
 * - Beneath, in fg-secondary `body`:
 *     elapsed:   $468.60 wasted since onset
 *     projected: $9,372.00 if undetected until next checkpoint
 * - If `cost.estimated === true`, tag the projected figure with a small
 *   `ESTIMATED` chip. NON-NEGOTIABLE. Being visibly careful about which numbers
 *   are measured earns more credit with an infrastructure audience than a
 *   bigger number does — and one of them will ask.
 * - Do NOT abbreviate ($0.3k, $312). The precision is part of why it reads as
 *   measured rather than guessed.
 * - Must not re-render on telemetry samples. Narrow selector.
 */
export function CostMeter(_props: CostMeterProps) {
  throw new Error("F-18");
}
