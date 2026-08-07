/**
 * ★ THE NEVER-CUT PANEL. Baseline vs current, for EVERY worker.
 *
 * This is where D-22 becomes visible instead of spoken. The detector does not
 * ask "is this worker slow?" — it asks "did this worker CHANGE?". That
 * distinction is the whole product, and without this panel it can only be
 * asserted verbally, which is exactly the kind of claim a judge discounts.
 *
 * ══════════════════════════════════════════════════════════════════════════
 * THE UN-FLAGGED ROWS ARE THE POINT. DO NOT FILTER THEM OUT.
 * ══════════════════════════════════════════════════════════════════════════
 * job_2 worker 5 sits at +8.6% baseline and stays near +8%. It is the single
 * most divergent worker on screen and we do not flag it. A panel that showed
 * only flagged workers would render that row invisible — and the row IS the
 * argument. The presenter points at it and says "that one is the slowest thing
 * here and it has always been the slowest thing here, so it is not an
 * incident."
 *
 * Same for job_1 worker 1: it can spike above worker 0 and still not fire,
 * because its excursion is not sustained. Both non-events need somewhere on
 * screen to be visible AS non-events.
 */

import { Panel } from "./Panel";
import { cn } from "@/lib/utils";
import { pp, signedPercent } from "@/lib/format";
import { useTelemetry } from "@/hooks/useTelemetry";
import { selectors, useStore } from "@/store";

export function BaselinePanel() {
  const baselines = useStore(selectors.baselines);
  const workers = useStore(selectors.workers);
  const phase = useStore(selectors.phase);
  const telemetry = useTelemetry();

  const ranks = Object.keys(workers)
    .map(Number)
    .sort((a, b) => a - b);
  const established = Object.keys(baselines).length > 0;

  return (
    <Panel
      label="Baseline vs current"
      meta={
        established
          ? "own baseline · delta"
          : (phase?.label ?? "establishing")
      }
      className="min-h-0"
    >
      {ranks.length === 0 ? (
        <div className="font-mono text-[12px] text-fg-tertiary">awaiting run</div>
      ) : (
        <div className="flex flex-col gap-[3px]">
          {ranks.map((rank) => {
            const baseline = baselines[rank];
            const current = telemetry.workers[rank]?.divergencePct ?? null;
            const hasBaseline = baseline !== undefined;
            const delta = hasBaseline && current !== null ? current - baseline : null;
            const flagged = workers[rank].status !== "nominal";

            return (
              <div
                key={rank}
                className={cn(
                  "grid grid-cols-[36px_1fr_1fr_64px] items-baseline gap-2",
                  "font-mono text-[12px] tabular-nums",
                  // Flagged rows are brighter, but UN-FLAGGED ROWS ARE NOT
                  // DIMMED AWAY. fg-secondary stays legible at ten metres;
                  // fg-tertiary is reserved for units and chart furniture.
                  flagged ? "text-fg" : "text-fg-secondary",
                )}
              >
                <span className="text-fg-secondary">r{rank}</span>
                <span title="this worker's own baseline divergence">
                  {hasBaseline ? signedPercent(baseline) : "—"}
                </span>
                <span title="current divergence from the cohort median">
                  {current === null ? "—" : signedPercent(current)}
                </span>
                <span
                  className={cn("text-right", flagged ? "text-warn" : "text-fg-tertiary")}
                  title="change from its OWN baseline — this is what the detector tests"
                >
                  {delta === null ? "—" : pp(delta, 1)}
                </span>
              </div>
            );
          })}
        </div>
      )}

      <p className="mt-2.5 border-t border-hairline pt-2 text-[12px] leading-[16px] text-fg-secondary">
        A worker that has <em className="not-italic text-fg">always</em> been slow has a large
        current value and a small delta. Only the delta fires.
      </p>
    </Panel>
  );
}
