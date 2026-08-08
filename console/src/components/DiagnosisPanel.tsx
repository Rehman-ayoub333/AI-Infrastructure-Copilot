/**
 * The verdict, its confidence, and the chain that produced it.
 *
 * The panel BORDER carries the agent's state: hairline while idle, `agent` cyan
 * while reasoning. That is the panel telling you a machine is working, without
 * a spinner and without a word of copy.
 *
 * ══════════════════════════════════════════════════════════════════════════
 * `used_fallback` MUST BE VISIBLE. Hiding it is a contract violation.
 * ══════════════════════════════════════════════════════════════════════════
 * A fallback diagnosis is a deterministic RULE-BASED template, not model
 * reasoning. Rendering one silently while the narration says "the agent worked
 * this out" would be the one lie this project cannot afford — and it is
 * precisely the claim a judge would test by pulling the network cable.
 */

import { Panel } from "./Panel";
import { Badge } from "./ui/badge";
import { ConfidenceArc } from "./ConfidenceArc";
import { EvidenceChain } from "./EvidenceChain";
import { ACT, actAccent, semantic } from "@/design/tokens";
import { deviceLabel, faultLabel } from "@/lib/format";
import { useAct } from "@/hooks/useAct";
import { selectors, useStore } from "@/store";
import type { Anomaly } from "@/types";

/**
 * The DETECTOR's verdict, from the anomaly it emitted.
 *
 * bench/labels.py maps a Substrate A silent anomaly to SILENT_STRAGGLER, so
 * this is the same classification the benchmark scores against — not a label
 * invented for the UI.
 */
function headlineFor(anomaly: Anomaly | null): string {
  if (anomaly === null) return "NO DETECTION";
  return anomaly.anomaly_class === "loud" ? "LOUD TRANSIENT" : "SILENT STRAGGLER";
}

/**
 * Did the agent actually attribute a CAUSE?
 *
 * `none` and `unknown` are explicit declines. `silent_straggler` is subtler: it
 * is a real FaultClass, but it only restates the detection -- "the cause is
 * that this worker is a straggler" is the observation, not an explanation. When
 * the agent returns it, the panel would print SILENT STRAGGLER twice, in two
 * slots, as though the second were additional information.
 *
 * All three mean the same thing to a viewer: no cause was attributed beyond
 * what the detector already said. The genuine causes -- colocation, GPU
 * sharing, I/O starvation, resource mismatch, hardware heterogeneity -- all
 * require Substrate B and all say something the detection does not.
 */
function isCauseDetermined(faultClass: string): boolean {
  return !["none", "unknown", "silent_straggler"].includes(faultClass);
}

export function DiagnosisPanel() {
  const act = useAct();
  const diagnosis = useStore(selectors.diagnosis);
  const anomaly = useStore(selectors.anomaly);
  const evidence = useStore(selectors.evidence);
  const source = useStore(selectors.diagnosisSource);
  const detectionHeadline = headlineFor(anomaly);
  const causeDetermined =
    diagnosis !== null && isCauseDetermined(diagnosis.fault_class);

  // Cyan from the moment evidence exists until the run moves on. The border is
  // the state; there is no spinner anywhere in this console.
  const reasoning = act === ACT.REASONING;
  const accent = reasoning ? semantic.agent : act >= ACT.IMPACT ? actAccent[act] : undefined;

  return (
    <Panel
      label="Diagnosis"
      accent={accent}
      meta={
        source ? (
          <span className="flex items-center gap-1.5">
            {/* STATED, NOT HIDDEN. "recorded" means a real model run captured
                earlier -- see demo/RECORDED_RUN.md. The deck says so out loud;
                this is the same honesty in the UI. */}
            <Badge tone="neutral">{source}</Badge>
          </span>
        ) : null
      }
      className="min-h-0 flex-[3]"
      bodyClassName="flex min-h-0 flex-col"
    >
      {/* ── SCROLLABLE NARRATIVE ────────────────────────────────────────────
          The verdict, the explanation and the ruled-out alternatives share one
          scroll region. They are unbounded text: the model writes 300-800
          characters of explanation plus three or four alternatives, and job_4's
          run produced more than either. Previously they simply overflowed the
          panel, were painted over by the panel below, and cut mid-sentence with
          no way to read the rest.

          Scrolling here is a deliberate amendment to FRONTEND_DESIGN section 6,
          which said only EvidenceChain scrolls. Losing the end of the agent's
          reasoning is far worse than a second scrollbar. */}
      <div className="min-h-0 flex-[3] overflow-y-auto pr-1">
      {diagnosis === null ? (
        <div className="flex items-center font-mono text-[12px] text-fg-tertiary">
          {reasoning ? "reasoning…" : "monitoring"}
        </div>
      ) : (
        <>
          {/* ── HEADLINE = THE DETECTOR'S VERDICT, NOT THE AGENT'S ──────────
              These are two different questions and they were being conflated.

              The DETECTOR classifies WHAT happened: a silent straggler, or a
              loud transient. That is a measured, deterministic result and it is
              never "none" when an anomaly exists.

              The AGENT determines WHY. With only Substrate A tools it often
              cannot -- there is no join to machine-level data, so "I cannot
              attribute a cause from this substrate" is the CORRECT answer, and
              FaultClass.NONE is how it says so.

              Rendering that agent answer in the headline slot printed "NONE" in
              hero type on the demo's hero case: a correct, honest piece of
              reasoning displayed as though the detector had found nothing. The
              detection verdict goes here; the cause goes below, and its absence
              is stated rather than shown as a void. */}
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-[22px] leading-[28px] font-medium text-fg">
                  {detectionHeadline}
                </span>
                {diagnosis.used_fallback ? (
                  <Badge tone="warn" title="rule-based fallback, not model reasoning">
                    fallback
                  </Badge>
                ) : null}
              </div>
              <div className="mt-0.5 font-mono text-[12px] text-fg-secondary">
                {deviceLabel(diagnosis.culprit_rank, diagnosis.culprit_node)}
              </div>
              <div className="mt-1.5 text-[13px] leading-[18px]">
                <span className="text-fg-tertiary">cause: </span>
                {causeDetermined ? (
                  <span className="text-fg">{faultLabel(diagnosis.fault_class)}</span>
                ) : (
                  <span className="text-fg-secondary">
                    not determined from Substrate A
                    <span className="text-fg-tertiary"> — no join to machine-level data</span>
                  </span>
                )}
              </div>
            </div>
            {/* shrink-0 so the arc cannot be overlapped by a long verdict --
                they collided at 1920x1080. */}
            <div className="shrink-0">
              <ConfidenceArc value={diagnosis.confidence} accent={accent} />
            </div>
          </div>

          <p className="mt-2 text-[15px] leading-[24px] text-fg">{diagnosis.explanation}</p>

          {diagnosis.used_fallback ? (
            <p className="mt-2 border-l-2 border-warn/50 pl-2 text-[13px] leading-[18px] text-warn">
              Produced by the deterministic fallback, not the model. The evidence below is
              rule-derived.
            </p>
          ) : null}

          {diagnosis.alternatives_considered.length > 0 ? (
            <div className="mt-3">
              <h3 className="text-[12px] tracking-wide text-fg-secondary uppercase">
                Ruled out
              </h3>
              <ul className="mt-1 flex flex-col gap-1">
                {diagnosis.alternatives_considered.map((alt, i) => (
                  <li key={i} className="text-[13px] leading-[18px] text-fg-secondary">
                    {alt}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </>
      )}
      </div>

      {/* ── EVIDENCE, WITH A GUARANTEED FLOOR ───────────────────────────────
          `shrink-0` and a min-height, because this is the panel that answers
          "is this just a wrapper?" and it must never be the thing that gets
          squeezed out. It was: a long verdict pushed the whole chain off the
          bottom of the screen on job_4, so the single most convincing element
          in the console was invisible in the state a reviewer was looking at.

          Sized by FLEX WEIGHT (2 against the narrative's 3) rather than a
          percentage max-height: a percentage resolves against the containing
          block only when that block's height is definite, and this one is a
          flex item inside a flex item inside a grid cell. Proportional weights
          need no such assumption, and the min-height still guarantees the floor
          when the viewport is short. */}
      <div className="mt-3 flex min-h-[132px] flex-[2] flex-col border-t border-hairline pt-2">
        <h3 className="mb-1 shrink-0 text-[12px] tracking-wide text-fg-secondary uppercase">
          Evidence
        </h3>
        <EvidenceChain evidence={evidence} />
      </div>
    </Panel>
  );
}
