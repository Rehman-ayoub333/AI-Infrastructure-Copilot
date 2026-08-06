/**
 * The agent's reasoning, streaming in as it happens.
 *
 * THIS PANEL IS THE ANSWER TO "is this just a wrapper?"
 *
 * It must read unmistakably as a machine working — querying, evaluating,
 * changing its mind — not as text appearing. Everything else in the console
 * could be a dashboard; this is the part that could not.
 *
 * The only scrolling element in the app.
 *
 * TODO F-16: implement.
 */

import type { Evidence } from "../types";

export interface EvidenceChainProps {
  entries: Evidence[];
  /** True while more entries are still expected — shows the pending indicator. */
  active: boolean;
}

/**
 * Implementation notes:
 *
 * - Entries animate in one at a time as they arrive, NOT all at once when the
 *   diagnosis completes. If the backend delivers them in one batch, stagger
 *   client-side at --stagger (40ms). The sequencing is the whole point: a judge
 *   must see it think, not see a finished transcript.
 * - Vertical connector line down the left, through a dot per entry. The line
 *   should draw itself between entries — cheap, and it makes the chain read as
 *   a chain rather than a list.
 * - Pending state at the tail while `active`: a dim pulsing dot in `agent`
 *   cyan. This is diegetic — it means "a tool call is in flight."
 * - Auto-scroll to newest, smooth, but only if already at the bottom. If a
 *   judge has scrolled up to read something, do not yank them away.
 * - Contradicting evidence (`supports_hypothesis === false`) is rendered MORE
 *   prominently than confirming evidence, with a ✗ and the ruled-out hypothesis
 *   struck through. An agent visibly discarding its own hypothesis is the
 *   single most convincing thing on screen.
 */
export function EvidenceChain(_props: EvidenceChainProps) {
  throw new Error("F-16");
}
