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
 *
 * ══════════════════════════════════════════════════════════════════════════
 * THE RUN COLUMN IS NOT OPTIONAL. WITHOUT IT THIS PANEL ARGUES AGAINST US.
 * ══════════════════════════════════════════════════════════════════════════
 * D-22 is a rule with TWO halves: a worker must diverge from its own baseline
 * by enough (delta) AND stay there long enough (persistence). This panel
 * originally showed only the delta.
 *
 * On job_1 that half alone contradicts the outcome. Measured from the detector
 * at the window where r0 fired (t=840-960), and over the whole run:
 *
 *     r0  delta +6.61pp   peak +8.71pp    run 3/3   -> FLAGGED
 *     r1  delta +6.98pp   peak +12.80pp   run 2/3   -> not flagged
 *
 * (An earlier version of this comment quoted "+4.4pp / +5.0pp", read off this
 * panel at one instant. The panel computes delta against the LATEST SAMPLE, so
 * those are not reproducible from a run; the figures above are, and they make
 * the same point more sharply. r1 got within ONE window of firing.)
 *
 * Rank 1 has the LARGER delta and was correctly ignored. A viewer seeing only
 * the delta column concludes the detector picked the wrong worker, or picked
 * arbitrarily. The run column is the entire explanation, and its absence turned
 * the panel that exists to justify the detection into evidence against it.
 */

import { Panel } from "./Panel";
import { cn } from "@/lib/utils";
import { pp, signedPercent } from "@/lib/format";
import { useTelemetry } from "@/hooks/useTelemetry";
import { selectors, useStore } from "@/store";

export function BaselinePanel() {
  const baselines = useStore(selectors.baselines);
  const runs = useStore(selectors.runs);
  const runsRequired = useStore(selectors.runsRequired);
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
        established ? "delta AND run — both required" : (phase?.label ?? "establishing")
      }
      /* ALL TEN ROWS MUST FIT. It truncated at r5 -- six of ten workers -- at
         1920x1080, because the panel had no height of its own and simply took
         what the column had left after the chart. The un-flagged rows are the
         entire point of this panel, so being the first thing squeezed is the
         one behaviour it cannot have.

         290px = header 34 + column head 18 + 10 rows at 18 + footnote 46 +
         body padding 12. `shrink-0` keeps it, and DivergenceChart absorbs the
         remainder -- it degrades gracefully with less height; a truncated
         worker list does not degrade, it lies by omission. */
      className="min-h-[290px] shrink-0"
      bodyClassName="flex min-h-0 flex-col"
    >
      {ranks.length === 0 ? (
        <div className="font-mono text-[12px] text-fg-tertiary">awaiting run</div>
      ) : (
        <div className="flex flex-col gap-[2px]">
          <div className="grid grid-cols-[30px_1fr_1fr_58px_44px] items-baseline gap-2 pb-1 text-[11px] tracking-wide text-fg-tertiary uppercase">
            <span />
            <span>baseline</span>
            <span>now</span>
            <span className="text-right">delta</span>
            <span className="text-right">run</span>
          </div>
          {ranks.map((rank) => {
            const baseline = baselines[rank];
            const current = telemetry.workers[rank]?.divergencePct ?? null;
            const hasBaseline = baseline !== undefined;
            const delta = hasBaseline && current !== null ? current - baseline : null;
            const flagged = workers[rank].status !== "nominal";
            const run = runs[rank];

            return (
              <div
                key={rank}
                className={cn(
                  "grid grid-cols-[30px_1fr_1fr_58px_44px] items-baseline gap-2",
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
                  title="change from its OWN baseline — half of the rule"
                >
                  {delta === null ? "—" : pp(delta, 1)}
                </span>
                <span
                  className={cn(
                    "text-right",
                    run >= runsRequired ? "text-warn" : "text-fg-tertiary",
                  )}
                  title={
                    `longest run of consecutive windows over BOTH gates; ` +
                    `${runsRequired} required to fire — the other half of the rule`
                  }
                >
                  {run === undefined ? "—" : `${run}/${runsRequired}`}
                </span>
              </div>
            );
          })}
        </div>
      )}

      <p className="mt-2 shrink-0 border-t border-hairline pt-1.5 text-[12px] leading-[16px] text-fg-secondary">
        Fires only on <em className="not-italic text-fg">both</em>: a delta from its own baseline,
        sustained for {runsRequired} consecutive windows. A always-slow worker has a big{" "}
        <span className="text-fg">now</span> and a small <span className="text-fg">delta</span>; a
        brief spike has a big delta and a short <span className="text-fg">run</span>.
      </p>
    </Panel>
  );
}
