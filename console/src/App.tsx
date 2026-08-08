/**
 * Layout only. No logic beyond reading `act` and owning the job selection.
 *
 * Instrument bento — DESIGN.md section 4 for the grid, section 6 for the acts.
 *
 *   ┌──────────────────────────────────────────────────────────────────┐
 *   │ StatusBar                                                 56px   │
 *   ├───────────────────────────────────┬──────────────────────────────┤
 *   │ CohortGrid                 ~24%   │ DiagnosisPanel               │
 *   ├───────────────────────────────────┤  + ConfidenceArc             │
 *   │ DivergenceChart            ~38%   │  + EvidenceChain      ~62%   │
 *   ├───────────────────────────────────┤                              │
 *   │ BaselinePanel              ~38%   │                              │
 *   ├──────────────────┬────────────────┼──────────────────────────────┤
 *   │ CostMeter        │ GroundTruth    │ RunbookPanel                 │
 *   └──────────────────┴────────────────┴──────────────────────────────┘
 *          left column 62%                    right column 38%
 *
 * Target 1920x1080. Must not break at 1440x900.
 * Nothing scrolls except EvidenceChain.
 *
 * `useStream` is mounted HERE, once. Never in a panel — a panel that opens its
 * own socket is a panel that opens a second one when it remounts.
 */

import { useState } from "react";
import { StatusBar } from "./components/StatusBar";
import { CohortGrid } from "./components/CohortGrid";
import { DivergenceChart } from "./components/DivergenceChart";
import { BaselinePanel } from "./components/BaselinePanel";
import { DiagnosisPanel } from "./components/DiagnosisPanel";
import { CostMeter } from "./components/CostMeter";
import { RunbookPanel } from "./components/RunbookPanel";
import { GroundTruthBadge } from "./components/GroundTruthBadge";
import { RunOutcome } from "./components/RunOutcome";
import { useSampleBuffer } from "./hooks/useSampleBuffer";
import { useStream } from "./hooks/useStream";
import { selectors, useStore } from "./store";

/** Read once at load: ?job=job_2&speed=60&diagnosis=recorded */
function initialJob(): string {
  if (typeof window === "undefined") return "job_1";
  return new URLSearchParams(window.location.search).get("job") ?? "job_1";
}

function streamParams() {
  const params = new URLSearchParams(window.location.search);
  return {
    speed: params.has("speed") ? Number(params.get("speed")) : undefined,
    // The demo runs `?diagnosis=recorded` so it needs no network at all. The
    // deck states plainly that the agent segment is a recorded run.
    diagnosis: params.get("diagnosis") ?? "auto",
  };
}

export default function App() {
  const [job, setJob] = useState(initialJob);
  const buffer = useSampleBuffer();
  const { speed, diagnosis } = streamParams();

  useStream({ job, speed, diagnosis }, buffer);

  const anomaly = useStore(selectors.anomaly);
  const suspectRank = useStore(selectors.suspectRank);

  return (
    <div className="flex h-screen w-screen flex-col gap-3 bg-base p-3 text-fg">
      <StatusBar job={job} onJobChange={setJob} />

      <main className="grid min-h-0 flex-1 grid-cols-[62fr_38fr] gap-3">
        {/* left column */}
        <div className="flex min-h-0 flex-col gap-3">
          <CohortGrid />
          <DivergenceChart
            cohort={buffer.cohort}
            suspect={buffer.suspect}
            version={buffer.version}
            suspectRank={suspectRank}
            onsetTs={anomaly?.onset_ts ?? null}
            detectedTs={anomaly?.detected_ts ?? null}
          />
          <BaselinePanel />
          <div className="flex shrink-0 flex-col gap-2">
            <GroundTruthBadge />
            <RunOutcome />
          </div>
        </div>

        {/* right column
            WEIGHTED 3:2, not evenly split. DiagnosisPanel carries unbounded
            model prose plus the evidence chain; RunbookPanel carries three or
            four fixed-size steps. An even split starved the one that needed the
            room and left slack in the one that did not.

            CostMeter is shrink-0 with a real floor: at min-h-[132px] its own
            content (56px hero + three rows) did not fit, so the ESTIMATED chip
            and the no-price note were the first things clipped -- and both are
            contract-mandated to be visible. */}
        <div className="flex min-h-0 flex-col gap-3">
          <DiagnosisPanel />
          <CostMeter />
          <RunbookPanel />
        </div>
      </main>
    </div>
  );
}
