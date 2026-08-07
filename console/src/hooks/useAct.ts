/**
 * Current act, derived from store state.
 *
 * Every component reads this and renders its own state for it. One source of
 * truth for "where are we in the demo" is what makes the choreography reliable
 * rather than fragile.
 *
 * DERIVED, NEVER ASSIGNED. There is no `setAct`. If you find yourself wanting
 * one, the state that would justify the new act belongs in the store instead —
 * an act that can be set is an act that can disagree with the data that
 * produced it, and then two panels show different halves of the demo.
 *
 * See docs/DESIGN.md section 6 for what each act looks like.
 */

import { actAccent, type Act } from "../design/tokens";
import { selectAct, useStore } from "../store";

export function useAct(): Act {
  return useStore(selectAct);
}

/** Accent colour for the current act. Act 0 returns nominal grey — unlit. */
export function useActAccent(): string {
  return actAccent[useStore(selectAct)];
}
