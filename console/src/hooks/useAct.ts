/**
 * Current act, derived from store state.
 *
 * Every component reads this and renders its own state for it. One source of
 * truth for "where are we in the demo" is what makes the choreography reliable.
 *
 * See docs/DESIGN.md section 6 for what each act looks like.
 *
 * TODO F-07: implement (thin selector wrapper).
 */

import type { Act } from "../design/tokens";

export function useAct(): Act {
  throw new Error("F-07");
}

/** Accent colour for the current act. Act 0 returns nominal grey — unlit. */
export function useActAccent(): string {
  throw new Error("F-07");
}
