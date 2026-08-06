/**
 * One step in the reasoning chain.
 *
 * TODO F-17: implement.
 */

import type { Evidence } from "../types";

export interface EvidenceEntryProps {
  entry: Evidence;
  isLast: boolean;
}

/**
 * Layout:
 *
 *   ●──  compare_ranks                          ✓
 *   │    rank=47 metric=iteration_time_ms
 *   │    Rank 47 median 4.1% above cohort; all
 *   │    other ranks within 0.6%.
 *
 * - Tool name in mono, `body`, fg-primary.
 * - Query args in mono, `micro`, fg-tertiary. Compact — this is texture that
 *   signals "real query," not something anyone reads at 10 metres.
 * - Finding in `body`, fg-secondary. This IS read. Keep it short in the prompt.
 * - ✓ in fg-tertiary when supporting; ✗ in `warn` when contradicting, plus
 *   strike-through on the ruled-out hypothesis.
 * - Entry animation: opacity 0->1, translateY 4px->0, --duration-panel,
 *   expo-out. Transform and opacity only.
 */
export function EvidenceEntry(_props: EvidenceEntryProps) {
  throw new Error("F-17");
}
