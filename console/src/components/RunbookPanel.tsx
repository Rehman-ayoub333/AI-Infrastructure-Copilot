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
  const reduced = useReducedMotion();

  return (
    <Panel
      label="Runbook"
      meta={
        runbook
          ? `${runbook.steps.length} steps · ~${duration(runbook.estimated_recovery_min * 60)} recovery`
          : null
      }
      className="min-h-0 flex-1"
      bodyClassName="min-h-0 overflow-hidden"
    >
      {runbook === null ? (
        <div className="font-mono text-[12px] text-fg-tertiary">awaiting diagnosis</div>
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
