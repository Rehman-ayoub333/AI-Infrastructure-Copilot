/**
 * Act 5. The payoff.
 *
 * The first and ONLY emerald in the entire session. A colour the judges have
 * not seen for four minutes lands like a cymbal. Spend it once, here.
 *
 * TODO F-21: implement.
 */

import type { GroundTruth } from "../store";

export interface GroundTruthBadgeProps {
  groundTruth: GroundTruth | null;
}

/**
 * Implementation notes:
 *
 * - Renders nothing before Act 5. Not hidden-with-opacity — absent.
 * - Content:
 *
 *     GROUND TRUTH  nic_degradation @ gpu-0031     MATCH
 *     detected in 90s
 *
 * - `confirmed` emerald border and text. Everything else on screen stays as it
 *   was — do not recolour the app in celebration. The contrast against four
 *   minutes of grey and red IS the effect.
 * - Entrance at --duration-beat (900ms), expo-out, opacity + 8px translateY.
 *   Slower than every other transition in the app, deliberately. It should feel
 *   like an arrival, and the presenter should be able to stop talking over it.
 * - Simultaneously, the FleetGrid's suspect cell ring goes emerald. That visual
 *   rhyme — the thing that lit up first is the thing confirmed correct — is the
 *   closing argument, made without words.
 * - On MISMATCH: render in `warn`, say so plainly, show what the truth was.
 *   Do not hide a miss. If it happens live, an honest miss handled calmly is
 *   survivable; a hidden one discovered by a judge is not.
 */
export function GroundTruthBadge(_props: GroundTruthBadgeProps) {
  throw new Error("F-21");
}
