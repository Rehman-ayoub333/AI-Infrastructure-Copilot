/**
 * The cohort. TEN WORKERS, NOT SIXTY-FOUR.
 *
 * The original design drew a 8x8 fleet of machines. This dataset is one
 * training job with ten ranks, and drawing sixty-four cells would be inventing
 * fifty-four workers that do not exist — on a slide whose entire argument is
 * that every number is real. Ten large, labelled cells also read better at ten
 * metres than sixty-four small ones.
 *
 * Status comes from the STORE (the detector's verdict). Values come from the
 * 10 Hz telemetry snapshot, never from the store — see useTelemetry.
 */

import { Panel } from "./Panel";
import { WorkerCell } from "./WorkerCell";
import { useTelemetry } from "@/hooks/useTelemetry";
import { selectors, useStore } from "@/store";

export function CohortGrid() {
  const workers = useStore(selectors.workers);
  const telemetry = useTelemetry();
  const ranks = Object.keys(workers)
    .map(Number)
    .sort((a, b) => a - b);

  return (
    <Panel
      label="Cohort"
      meta={ranks.length > 0 ? `${ranks.length} workers` : null}
      className="min-h-[132px]"
    >
      {ranks.length === 0 ? (
        <div className="flex h-full items-center font-mono text-[12px] text-fg-tertiary">
          awaiting run
        </div>
      ) : (
        <div className="grid grid-cols-5 gap-2">
          {ranks.map((rank) => (
            <WorkerCell
              key={rank}
              rank={rank}
              status={workers[rank].status}
              divergencePct={telemetry.workers[rank]?.divergencePct ?? null}
            />
          ))}
        </div>
      )}
    </Panel>
  );
}
