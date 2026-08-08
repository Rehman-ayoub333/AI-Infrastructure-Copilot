/**
 * The number they repeat to each other afterwards.
 *
 * ══════════════════════════════════════════════════════════════════════════
 * IT READS IN GPU-HOURS, NOT DOLLARS.
 * ══════════════════════════════════════════════════════════════════════════
 * No GPU-hour price for this hardware is cited anywhere in the project, and
 * wasted GPU-hours are measured directly from the trace while a price is not in
 * the trace at all. The dollar row renders ONLY when the operator configured a
 * price together with its source — never a console-side default.
 *
 * `estimated` MUST be visible. Hiding it is a contract violation (FT-11): every
 * dollar figure is estimated by construction, and anything derived from the
 * assumed checkpoint interval is too.
 *
 * Subscribes to `cost` alone. It must NOT re-render on telemetry — that is what
 * keeping SAMPLE out of the store buys, and it is the thing to verify in the
 * profiler before the demo rather than after it fails.
 */

import { Panel } from "./Panel";
import { Badge } from "./ui/badge";
import { gpuHours, percent, usd } from "@/lib/format";
import { useCountUp } from "@/hooks/useCountUp";
import { selectors, useStore } from "@/store";

export function CostMeter() {
  const cost = useStore(selectors.cost);
  const elapsedWaste = useCountUp(cost?.elapsed_waste_gpu_hours ?? 0);

  return (
    <Panel
      label="Wasted capacity"
      meta={cost ? `${cost.gpu_count} GPUs · whole cohort` : null}
      className="min-h-[196px] shrink-0"
    >
      {cost === null ? (
        <div className="font-mono text-[56px] leading-[60px] tabular-nums text-fg-tertiary">
          0.00
        </div>
      ) : (
        <div className="flex h-full flex-col justify-between">
          <div>
            <div className="font-mono text-[56px] leading-[60px] tabular-nums text-critical">
              {elapsedWaste.toFixed(2)}
            </div>
            <div className="-mt-1 font-mono text-[13px] text-fg-secondary">
              GPU-hours wasted · {gpuHours(cost.burn_rate_gpu_hours_per_min * 60)}/h burn
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-[12px] text-fg-secondary">
            <span>{percent(cost.degradation_factor)} degraded</span>
            <span>
              +{cost.projected_waste_gpu_hours.toFixed(2)} by next checkpoint
            </span>
            {/* MANDATORY. Never hidden, never de-emphasised. */}
            {cost.estimated ? <Badge tone="warn">estimated</Badge> : null}
          </div>

          {/* Only with a cited price. The source rides alongside so the number
              can never appear without its provenance. */}
          {cost.burn_rate_usd_per_min !== null && cost.elapsed_waste_usd !== null ? (
            <div className="font-mono text-[13px] text-fg-secondary">
              {usd(cost.elapsed_waste_usd)}
              {cost.price_source ? (
                <span className="ml-2 text-fg-tertiary">@ {cost.price_source}</span>
              ) : null}
            </div>
          ) : (
            <div className="text-[12px] leading-[16px] text-fg-tertiary">
              No GPU-hour price is cited for this hardware, so none is invented. Apply your own.
            </div>
          )}
        </div>
      )}
    </Panel>
  );
}
