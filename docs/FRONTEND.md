# Frontend architecture

Read `docs/DESIGN.md` first — it defines *what* this looks like. This file defines *how*
it is built.

---

## 1. Stack, and why each piece is here

| Layer | Choice | Why this and not the alternative |
|---|---|---|
| Framework | React 18 + Vite + TS | Fast HMR; you will iterate on the choreography many times |
| Styling | Tailwind v4 | v4's CSS-first config means no `tailwind.config.js` to maintain |
| Primitives | shadcn/ui (Radix) | Copy-in, not a dependency. Restyle freely; no fighting a design system. |
| Motion | `motion` (v11+, `motion/react`) | One animation library. Not two. |
| Charts | Recharts + a 300-point window | See §5 — the perf problem is solved in the data layer, not the chart layer |
| Icons | `lucide-react` | Consistent 1.5px stroke matches the hairline aesthetic |
| Fonts | `geist` (Sans + Mono) | Self-hosted. **The demo runs offline — no Google Fonts CDN.** |
| State | `zustand` | ~1KB. Prevents the prop-drilling mess this app would otherwise become. |
| Utils | `clsx` + `tailwind-merge` | shadcn's `cn()` convention |

**Not installed, deliberately:** three.js, @react-three/*, gsap, lenis, tremor,
aceternity, magic-ui. See `DESIGN.md` §9.

---

## 2. File map

```
console/
├── components.json              shadcn config
├── package.json
├── vite.config.ts
├── tsconfig.json
├── index.html
└── src/
    ├── main.tsx
    ├── App.tsx                  layout only — no logic
    ├── index.css                theme: tokens as CSS vars, fonts, base
    ├── types.ts                 mirrors src/copilot/models.py
    ├── store.ts                 zustand: the single event-driven store
    ├── api.ts                   WebSocket + REST client
    │
    ├── design/
    │   └── tokens.ts            TS mirror of the CSS vars, for chart configs
    │
    ├── lib/
    │   ├── utils.ts             cn()
    │   └── format.ts            currency, duration, percent, node IDs
    │
    ├── hooks/
    │   ├── useStream.ts         wires api.ts -> store
    │   ├── useSampleBuffer.ts   downsampling ring buffer (see §5)
    │   ├── useCountUp.ts        odometer animation for CostMeter
    │   └── useAct.ts            derives the current act from store state
    │
    ├── components/
    │   ├── ui/                  shadcn primitives (badge, card, tooltip, ...)
    │   ├── StatusBar.tsx
    │   ├── FleetGrid.tsx
    │   ├── NodeCell.tsx
    │   ├── DivergenceChart.tsx
    │   ├── DiagnosisPanel.tsx
    │   ├── ConfidenceArc.tsx
    │   ├── EvidenceChain.tsx
    │   ├── EvidenceEntry.tsx
    │   ├── CostMeter.tsx
    │   ├── RunbookPanel.tsx
    │   ├── RunbookStep.tsx
    │   ├── GroundTruthBadge.tsx
    │   ├── ScenarioPicker.tsx
    │   └── Panel.tsx            shared frame: label + hairline border
```

---

## 3. State

One zustand store. One reducer-ish `applyEvent(envelope)` entry point. Every WebSocket
message goes through it; nothing else mutates state.

```
StoreState
  connection      "connecting" | "open" | "closed"
  scenario        { name, gpuCount, startedAt } | null
  act             0 | 1 | 2 | 3 | 4 | 5        ← derived, drives all visual state
  nodes           Record<nodeId, { status, rank, lastValue }>
  series          { cohort: Point[], suspect: Point[] }   ← capped, see §5
  anomaly         Anomaly | null
  diagnosis       Diagnosis | null
  evidence        Evidence[]                   ← appended as it streams
  cost            CostImpact | null
  runbook         Runbook | null
  groundTruth     { match: boolean, label: IncidentLabel, timeToDetectS: number } | null
```

**`act` is derived, never set directly:**

```
0 NOMINAL      scenario active, no anomaly
1 DETECTION    anomaly !== null, diagnosis === null
2 REASONING    evidence.length > 0, diagnosis === null
3 IMPACT       diagnosis !== null, cost !== null
4 ACTION       runbook !== null
5 CONFIRMATION groundTruth !== null
```

Every component reads `act` and renders its own state for it. This is the whole reason
the choreography is reliable: there is exactly one source of truth for "where are we in
the demo," so panels cannot disagree.

---

## 4. Data flow

```
FastAPI ──WebSocket──> api.ts ──> useStream ──> store.applyEvent ──> selectors ──> components
                                                       │
                                          useSampleBuffer downsamples
                                          the SAMPLE firehose before it
                                          ever reaches the store
```

Components subscribe with **narrow selectors**. `CostMeter` must not re-render when a
telemetry sample arrives. Assume this will be got wrong once and profile it before the
demo.

---

## 5. Performance — the one real risk

At 60× replay with 64 GPUs and ~6 metrics, the backend produces on the order of
**thousands of samples per second**. Naively pushing those into React state will drop
frames during the exact 90 seconds that matter.

Three defences, in order of importance:

1. **Backend batches.** `api/ws.py` aggregates samples per tick rather than sending one
   envelope each. Fix it there first — it's cheaper than fixing it here.
2. **`useSampleBuffer` is a ring buffer with downsampling.** The chart shows a rolling
   window of **300 points maximum**, ever. New samples are bucketed into the existing
   300 slots, not appended. Memory is constant and Recharts stays comfortable.
   *This is why Recharts is fine and Tremor/uPlot are unnecessary — the problem is
   solved in the data layer.*
3. **Fleet grid updates throttled to 10Hz.** The human eye cannot use more, and 64 cells
   re-rendering at 60Hz is pure waste.

**Budget:** 16ms frames throughout the reveal. Profile with React DevTools before the
demo, not after it fails.

**Escape hatch:** if the chart still drops frames after all three, swap Recharts for
`uplot` behind the same `DivergenceChart` props. Do not do this preemptively.

---

## 6. Component contracts

Each component is a pure function of props + narrow store selectors. Props interfaces
live in the stub files themselves.

| Component | Owns | Must not |
|---|---|---|
| `App` | Grid layout only | Contain any logic or store subscriptions beyond `act` |
| `Panel` | Border, label, padding | Know what's inside it |
| `StatusBar` | Job/step/elapsed/conn | Ever become the visual focus |
| `FleetGrid` | 64 cells, throttled | Re-render on every sample |
| `NodeCell` | One cell's colour + ring | Hold state |
| `DivergenceChart` | 2 lines + delta band | Receive more than 300 points |
| `DiagnosisPanel` | Verdict, border state | Render evidence itself — delegate |
| `ConfidenceArc` | Arc + label | Hide low confidence |
| `EvidenceChain` | Scroll + stagger | Animate on every parent re-render |
| `CostMeter` | Odometer digits | Re-render from sample events |
| `RunbookPanel` | Steps + copy | Execute anything without confirmation |
| `GroundTruthBadge` | The Act 5 beat | Appear more than once |

---

## 7. Offline requirement

`make demo` must run with no network. For the frontend that means:

- **Fonts self-hosted** via the `geist` npm package. No Google Fonts link, no CDN.
- No runtime-fetched images, icons, or JSON.
- Vite build must serve fully from `dist/`.
- Test it: disable your network adapter, run `make demo`, confirm nothing degrades.

Do this test at least twice before the event. It is the cheapest insurance in the project.

---

## 8. Build order

Follow `docs/TASKS.md` Phase 7. The ordering principle: **make it correct in grey
before you make it beautiful.** Every act should work in flat monochrome first, then get
its colour and motion pass. If you build the polish first you will have a gorgeous
console that shows the wrong thing, and no time left to find out why.

Milestone D in TASKS.md is "the 20-second clip exists." Record it the moment it does.
