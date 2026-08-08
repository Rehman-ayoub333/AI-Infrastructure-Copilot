/**
 * NON-EVENT 3, MADE VISIBLE.
 *
 * `job_2` streaming start to finish and detecting nothing is a RESULT — the
 * negative control passing — not an empty screen. Without something explicit
 * here, a clean control run looks identical to a console that silently failed
 * to connect, and the presenter has nothing to point at while saying "look what
 * did NOT happen."
 *
 * So a completed run always states its own outcome, and a zero on the control
 * job is rendered as the affirmative claim it is rather than as an absence.
 *
 * NOT emerald. `confirmed` green is spent exactly once, at ground truth. A
 * clean control run is NOMINAL, and nominal is unlit.
 */

import { motion } from "motion/react";
import { motion as tokens } from "@/design/tokens";
import { entrance, useReducedMotion } from "@/hooks/useReducedMotion";
import { selectors, useStore } from "@/store";

export function RunOutcome() {
  const summary = useStore(selectors.summary);
  const reduced = useReducedMotion();
  if (summary === null) return null;

  const clean = summary.anomalies === 0;

  return (
    <motion.div
      {...entrance(reduced, 0, 0, tokens.reveal)}
      className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-[8px] border border-hairline bg-panel px-3 py-2"
    >
      <span className="font-mono text-[13px] tracking-wide text-fg uppercase">
        run complete · {summary.anomalies} detection{summary.anomalies === 1 ? "" : "s"}
      </span>
      {clean && summary.negativeControl ? (
        <span className="text-[13px] leading-[18px] text-fg-secondary">
          Negative control passed. The slowest worker on screen was never flagged, because it
          never <em className="not-italic text-fg">changed</em>.
        </span>
      ) : null}
    </motion.div>
  );
}
