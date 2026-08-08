/**
 * The action. This is what separates the product from a dashboard.
 *
 * Grafana tells you something is wrong. This tells you what to type. Steps
 * stagger in at 40ms — diegetic, because each one was generated from the
 * diagnosis that just landed.
 */

import { motion } from "motion/react";
import { Panel } from "./Panel";
import { RunbookStep } from "./RunbookStep";
import { motion as tokens } from "@/design/tokens";
import { entrance, useReducedMotion } from "@/hooks/useReducedMotion";
import { duration } from "@/lib/format";
import { selectors, useStore } from "@/store";

export function RunbookPanel() {
  const runbook = useStore(selectors.runbook);
  const diagnosis = useStore(selectors.diagnosis);
  const reduced = useReducedMotion();

  return (
    <Panel
      label="Runbook"
      meta={
        runbook
          ? `${runbook.steps.length} steps · ~${duration(runbook.estimated_recovery_min * 60)} recovery`
          : null
      }
      className="min-h-0 flex-[2]"
      bodyClassName="min-h-0 overflow-y-auto"
    >
      {runbook === null ? (
        /* NEVER CLAIM TO BE WAITING FOR SOMETHING ALREADY ON SCREEN.
           This read "awaiting diagnosis" while a completed diagnosis was
           displayed directly above it. A console that visibly contradicts
           itself costs the audience's trust in every other number on the
           screen, and it is the cheapest possible way to lose it. The backend
           gap that made the window ~20s wide is fixed too; this copy is the
           other half, and it stays correct even if the gap returns. */
        <div className="font-mono text-[12px] text-fg-tertiary">
          {diagnosis === null ? "awaiting diagnosis" : "generating remediation…"}
        </div>
      ) : (
        <ol className="divide-y divide-hairline">
          {runbook.steps.map((step, i) => (
            <motion.div
              key={step.order}
              {...entrance(reduced, i, tokens.stagger, tokens.panel)}
            >
              <RunbookStep step={step} />
            </motion.div>
          ))}
        </ol>
      )}
    </Panel>
  );
}
