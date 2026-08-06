/**
 * The action. This is what separates the project from a dashboard.
 *
 * Grafana tells you something is wrong. This tells you what to type. Lead with
 * it — a judge who takes away only one distinction should take away this one.
 *
 * TODO F-19: implement.
 */

import type { Runbook } from "../types";

export interface RunbookPanelProps {
  runbook: Runbook | null;
}

/**
 * Implementation notes:
 *
 * - Act 0-3: dim resting state. Do not hide the panel — an empty slot that
 *   fills is a better beat than a panel that appears.
 * - Act 4: steps stagger in at 40ms via <RunbookStep>.
 * - Header: estimated_recovery_min and estimated_savings_usd. The savings
 *   figure should visually rhyme with the CostMeter — same mono, smaller size.
 *   The narrative is "this much was burning; this much is saved."
 * - Copy-all button, top right. Small, mono, lucide Copy icon.
 * - Do not execute anything without an explicit confirm, even for automatable
 *   low-risk steps. "It proposes; the operator disposes" is the answer to
 *   "what if it's wrong?" and the UI has to actually behave that way.
 */
export function RunbookPanel(_props: RunbookPanelProps) {
  throw new Error("F-19");
}
