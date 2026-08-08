# Frontend design

**Owns:** component architecture, state, performance, panel contracts.
**Companion to:** `DESIGN.md` (visual system — colour, type, motion, choreography).
`FRONTEND.md` is superseded by this document; treat this as canonical.

---

## 1. Product decision: one screen, no navigation, no chat

| Rejected | Why |
|---|---|
| Chat interface | Reframes the product as a wrapper. **The single biggest scoring liability available.** |
| Multi-page dashboard | A judge must never wonder what is on another tab |
| Configurable layout | Zero demo value, real complexity |
| Dark-mode toggle | It is already dark; a toggle is a distraction |

**One screen, six panels, five acts.** Everything the judge needs is visible at all times.

---

## 2. Stack

| Layer | Choice | Rationale |
|---|---|---|
| Framework | React 18 + Vite + TS | fast HMR; the choreography needs many iterations |
| Styling | Tailwind v4 (`@theme`) | CSS-first config, no `tailwind.config.js` |
| Primitives | shadcn/ui via **`shadcn@canary`** | `@latest` generates v3 components that silently mismatch |
| Motion | `motion` (v11+) | one animation library, not two |
| Charts | Recharts + 300-pt cap | perf solved in the data layer (§5) |
| Icons | `lucide-react` | 1.5px stroke matches the hairline aesthetic |
| Fonts | **`@fontsource-variable/geist` + `@fontsource/geist-mono`** | the `geist` npm package is Next-only and breaks under Vite |
| State | `zustand` | ~1KB, narrow selectors, no provider tree |

**Not installed, deliberately:** three.js, R3F, drei, spline, gsap, lenis, rive, tremor,
aceternity, magic-ui. Reasoning in `DESIGN.md` §9.

---

## 3. Component tree

```
App                                    layout only; mounts useStream once
├── StatusBar                          job · window · elapsed · conn · JobPicker
├── CohortGrid                         10 worker cells  ← NOT 64
│   └── WorkerCell ×10                 memoised; ring is the non-colour signal
├── DivergenceChart                    suspect vs cohort median; FIXED Y domain
├── BaselinePanel                      per-worker baseline vs current delta   ★
├── DiagnosisPanel                     verdict + border carries agent state
│   ├── ConfidenceArc                  arc, not bar; never rounds up
│   └── EvidenceChain                  the only scrolling element
│       └── EvidenceEntry ×n           contradictions rendered MORE prominently
├── CostMeter                          hero mono; ESTIMATED chip mandatory
├── RunbookPanel                       the action
│   └── RunbookStep ×n                 risk chips; real ids
└── GroundTruthBadge                   Act 5; the only emerald in the session
```

★ **`BaselinePanel` is new and is the most important addition since validation.** It renders
each worker's own baseline divergence alongside its current value. It is how the audience *sees*
why worker 5 in the control job is not flagged: its baseline is +9 % and it is still at +8 %.
Without this panel, the central algorithmic insight (D-22) is invisible and has to be explained
in words. With it, the explanation is on screen.

---

## 4. State

Single zustand store. One entry point: `applyEvent(envelope)`.

```
StoreState
  connection    "connecting" | "open" | "closed"
  run           { jobId, cohortSize, startedAt, phase } | null
  phase         "baseline" | "detecting" | "diagnosing" | "complete"   ← from backend
  baselines     Record<rank, number>          per-worker baseline divergence
  workers       Record<rank, WorkerState>     status, current divergence, delta
  series        { cohort: Point[], suspect: Point[] }   capped at 300
  anomaly       Anomaly | null
  diagnosis     Diagnosis | null
  evidence      Evidence[]                    appended as it streams
  cost          CostImpact | null
  runbook       Runbook | null
  groundTruth   GroundTruth | null
```

**`act` is derived, never stored:**

| act | Condition |
|---|---|
| 0 NOMINAL | run active, no anomaly |
| 1 DETECTION | `anomaly !== null && diagnosis === null` |
| 2 REASONING | `evidence.length > 0 && diagnosis === null` |
| 3 IMPACT | `diagnosis !== null && cost !== null` |
| 4 ACTION | `runbook !== null` |
| 5 CONFIRMATION | `groundTruth !== null` |

One source of truth for "where are we in the demo" means panels cannot disagree — which is what
makes the choreography reliable rather than fragile.

---

## 5. Performance

**Budget: 16 ms frames throughout the reveal.** Three defences, in order of leverage:

1. **Backend batches** `SAMPLE` per 100 ms tick (≤20 msg/s). Fix here first — cheapest.
2. **`useSampleBuffer`** — ring buffer, **hard cap 300 points**. New samples are *bucketed into*
   existing slots, not appended. Constant memory. **Return a stable array reference** or
   Recharts' memoisation is defeated and the savings vanish.
3. **Grid throttled to 10 Hz.** The eye cannot use more; 10 cells at 60 Hz is waste.

`SAMPLE` envelopes **never enter the zustand store**. They go through the buffer. Otherwise
thousands of state updates per second drop frames at exactly the wrong moment.

**Verify with React DevTools:** `CostMeter` must not re-render on telemetry samples. Assume this
gets got wrong once; profile before the demo, not after it fails.

---

## 6. Panel contracts

| Component | Owns | Must not |
|---|---|---|
| `App` | grid layout, mounts `useStream` | contain logic beyond reading `act` |
| `StatusBar` | job/window/elapsed/conn | become the visual focus; **connection dot is grey, never green** |
| `CohortGrid` | 10 cells, 10 Hz | re-render per sample |
| `WorkerCell` | one cell's colour + ring | hold state |
| `DivergenceChart` | 2 lines + delta band | receive >300 points; **auto-scale Y** |
| `BaselinePanel` | baseline, current, delta **and run length**, per worker | hide workers that are not flagged — **the un-flagged ones are the point**; show delta without run — **that half alone argues against the detection** |
| `DiagnosisPanel` | **detection** verdict as headline, **cause** as a secondary line, border state, its own two scroll regions | render the agent's `fault_class` as the headline — see below; let either scroll region starve the other |
| `ConfidenceArc` | arc + label | hide or de-emphasise low confidence |
| `EvidenceChain` | scroll + stagger | animate on every parent re-render; **be the thing that gets squeezed out** |
| `CostMeter` | odometer digits | re-render from sample events; abbreviate the number |
| `RunbookPanel` | steps + copy | execute without explicit confirm |
| `GroundTruthBadge` | the Act 5 beat | appear more than once; hide a MISMATCH |

### AMENDED: DiagnosisPanel scrolls too

This document originally said only `EvidenceChain` scrolls. **That was wrong, and
it produced a real bug.**

Found reviewing `job_4` at DIAGNOSING on 1920×1080: the agent's explanation ran
past the panel, was painted over by `CostMeter` below it, and was cut
mid-sentence — *"only 9 of 182 windows ever…"* — with no scrollbar anywhere. The
most important text on the screen was unreadable. The evidence chain was not
visible at all in that state, pushed off the bottom by the verdict above it.

The root cause was general, not local: `Panel`'s body had no `overflow` bound. A
flex child shrinks; its overflowing **content** does not. Every panel could
paint over its neighbour, and one did.

So:

1. **Every `Panel` body clips or scrolls its own content.** Asserted in
   `App.test.tsx` across every rendered section.
2. **`DiagnosisPanel` has two scroll regions**, weighted 3:2 — narrative
   (verdict, explanation, ruled-out alternatives) and evidence. Proportional
   weights rather than a percentage max-height, because a percentage resolves
   only against a definite containing block and this one is a flex item inside a
   flex item inside a grid cell.
3. **Evidence has a 132px floor.** It is the answer to "is this just a wrapper?"
   and must never be what gets squeezed out — which is exactly what happened.

Losing the end of the agent's reasoning is far worse than a second scrollbar.

**Measured at the two target sizes**, on `job_1`'s 601-character explanation:

| | 1920×1080 (projector) | 1440×900 (laptop) |
|---|---|---|
| **left** CohortGrid | 132px | 132px |
| DivergenceChart | 434px | 254px |
| BaselinePanel | 290px — **all 10 rows** | 290px — **all 10 rows** |
| **right** DiagnosisPanel | 461px | 353px |
| ├ narrative | 237px | 155px |
| └ evidence | 158px | 132px (floor) |
| CostMeter | 196px | 196px |
| RunbookPanel | 307px | 235px |
| Explanation visible unscrolled | **7 of 8 lines** | **3 of 11 lines** |

`BaselinePanel` is `shrink-0` at 290px and `DivergenceChart` absorbs the
remainder. It had no height of its own and truncated at **r5 — six of ten
workers — at 1920×1080**. The un-flagged rows are the entire point of that
panel, so being the first thing squeezed is the one behaviour it cannot have. A
chart with less height degrades gracefully; a truncated worker list lies by
omission.

At the projector size the explanation is effectively fully visible. At laptop
size it scrolls — acceptable under "must not break at 1440×900", and the reason
the scroll region exists.

### Two verdicts, two slots

**The headline is the DETECTOR's classification. The cause is the AGENT's, and
it goes on a separate line.**

They answer different questions and conflating them printed `NONE` in hero type
on the demo's hero case. The detector says WHAT happened — silent straggler or
loud transient — a measured, deterministic result that is never "none" when an
anomaly exists, and the same classification `bench/labels.py` scores against.
The agent says WHY, and with only Substrate A tools it frequently cannot: there
is no join to machine-level data, so `FaultClass.NONE` is the correct, honest
answer. Rendered in the headline slot it looked like the detector had found
nothing.

`none`, `unknown` **and `silent_straggler`** all render as *"cause: not
determined from Substrate A"*. The third is subtler than the other two: it is a
real `FaultClass`, but it only restates the detection, so showing it would print
the same words twice in two slots as though the second were new information. The
causes that say something the detection does not — colocation, GPU sharing, I/O
starvation, resource mismatch, hardware heterogeneity — all require Substrate B.

### The fixed-Y-domain rule

`DivergenceChart` **must not auto-scale**. A 10 % divergence auto-scaled fills the panel and
looks enormous; a judge who reads charts will call it misleading, and they would be right. The
entire argument is that 10 % is *simultaneously* invisible to thresholds and worth real money.
Inflating it destroys the argument it was meant to support.

Fix the domain around the cohort median with generous padding. Let 10 % look like 10 %.

---

## 7. Choreography → component mapping

| Act | Visual | Components |
|---|---|---|
| 0 NOMINAL | all grey, breathing; `BASELINE — n/10` | CohortGrid, BaselinePanel, StatusBar |
| 1 DETECTION | one cell amber + ring; suspect line appears | WorkerCell, DivergenceChart |
| 2 REASONING | panel border → cyan; evidence streams 40 ms | DiagnosisPanel, EvidenceChain |
| 3 IMPACT | count-up, odometer, delta band shaded | CostMeter, DivergenceChart |
| 4 ACTION | steps stagger in | RunbookPanel |
| 5 CONFIRMATION | emerald badge 900 ms + matching ring | GroundTruthBadge, WorkerCell |

**Three non-events that must be visible as non-events:**

1. Worker 1's single-window spike → **no cell change**. Proof persistence works.
2. Worker 5 in job_2 at +8 % → **no cell change**, but `BaselinePanel` shows baseline +9 %.
   Proof the delta rule works.
3. `job_2` end to end → **zero detections**. Proof we do not cry wolf.

Non-events are hard to notice and easy to under-design. Each needs a place on screen where the
presenter can point and say "look what did *not* happen."

---

## 8. Offline requirement

- Fonts self-hosted via Fontsource. **No CDN, no Google Fonts.**
- No runtime-fetched images, icons, or JSON.
- Vite build serves fully from `dist/`.
- **Test with the network adapter disabled, twice, before the event.**

---

## 9. Failure cases

| Failure | Behaviour |
|---|---|
| WebSocket drops | **hold the last frame**, small reconnecting marker. Never blank — blanking reads as a crash. |
| Malformed envelope | ignore silently; do not kill the stream |
| Unknown envelope type | ignore (forward-compatible) |
| Chart >300 points | buffer bug; assert in dev |
| Fonts fail to load | system fallback is acceptable but ugly — catch in F-09 |
| `estimated` / `used_fallback` not rendered | **contract violation** — these must never be hidden |

---

## 10. Build order and future work

**Make it correct in grey before you make it beautiful.** Every act must render the right data
in flat monochrome first, then one colour-and-motion pass. Building polish first yields a
gorgeous console showing the wrong thing, with no time left to find out why.

**Future:** incident history browser · benchmark table rendered live from `/api/bench/latest` ·
Substrate B machine drill-down · side-by-side job comparison · export incident as PDF.
