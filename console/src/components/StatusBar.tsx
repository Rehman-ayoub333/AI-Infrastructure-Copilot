/**
 * Top strip. Dense, mono, never the focus.
 *
 * TODO F-22: implement.
 */

export interface StatusBarProps {
  jobId: string | null;
  step: number | null;
  elapsedS: number;
  scenarioName: string | null;
  gpuCount: number | null;
  connection: "connecting" | "open" | "closed";
}

/**
 * Layout, left to right:
 *
 *   AI INFRASTRUCTURE COPILOT | job-001 · step 41,200 · t+0510s · 64 GPU
 *                                        [ScenarioPicker]  ● connected
 *
 * - Product name in `label`, uppercase, tracking-wide, fg-secondary. Small.
 *   The console is the product; the wordmark should not compete with it.
 * - Job metadata in mono `body`, fg-tertiary, separated by middots.
 * - Connection dot: `nominal` when open. NOT green — green is reserved for the
 *   Act 5 ground-truth match and nothing else. A green "connected" dot would
 *   spend the emerald four minutes early and blunt the payoff.
 * - `warn` amber while reconnecting. Never blank the console on disconnect;
 *   hold the last frame.
 * - 56px tall, hairline bottom border.
 */
export function StatusBar(_props: StatusBarProps) {
  throw new Error("F-22");
}
