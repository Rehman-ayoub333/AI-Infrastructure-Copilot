# Design system — the Instrument

The console is judged in a specific place: a convention centre ballroom, on a projector,
from ten metres away, by people who have spent their careers looking at real operations
tooling. Every decision below follows from that.

**Aesthetic reference points:** Linear · Vercel dashboard · Bloomberg terminal ·
NASA flight control · a Teenage Engineering panel.
**Explicitly NOT:** glassmorphism, aurora gradients, VisionOS, 3D scenes, marketing-page
animation libraries. Reasoning in §9.

---

## 1. Two rules that generate everything else

### Rule 1 — The dark-console principle: nominal is unlit

Most dashboards paint everything green when healthy. That is backwards. It trains the
eye to ignore colour, so when something finally *is* wrong, the red competes with
sixty-three greens for attention.

Real control rooms invert this. A nuclear or aviation console is **dark when nominal**.
Light means exception. Nothing else.

So: **healthy is grey.** The entire screen sits in a narrow band of near-monochrome
until something happens. Then exactly one element changes colour, and the eye goes
there with no effort at all.

This is simultaneously more beautiful, more correct, and cheaper to build than a
gradient-heavy design. It is also the thing most likely to make an operations person in
the audience nod.

### Rule 2 — All motion is diegetic

Every animation must encode information. If an animation would still look the same with
no data flowing, delete it.

- The divergence line pulling away from the cohort — **carries data**. Keep.
- The cost meter counting up in real time — **carries data**. Keep.
- Evidence entries appearing as the agent produces them — **carries data**. Keep.
- Sparkles, meteors, spotlight sweeps, parallax, floating orbs — **decorative**. Delete.

Decorative motion tells a judge you had spare time. Diegetic motion tells them the
system is live. Only one of those helps.

---

## 2. Colour

Five colours. Each means exactly one thing. Never reuse them.

### Surfaces (the 95% case)

| Token | Hex | Use |
|---|---|---|
| `bg-base` | `#0A0B0D` | Page. Near-black, deliberately not `#000` — projectors crush pure black and you lose all panel definition. |
| `bg-panel` | `#101216` | Panel fill |
| `bg-elevated` | `#171A1F` | Hover, popover, active row |
| `border-hairline` | `#20242B` | Default 1px border. Hairline borders, not drop shadows. |
| `border-strong` | `#2C3138` | Focus, active panel |

### Text

| Token | Hex | Contrast on base | Use |
|---|---|---|---|
| `text-primary` | `#F2F4F7` | 17:1 | Values, headings |
| `text-secondary` | `#98A2B3` | 7.4:1 | Labels |
| `text-tertiary` | `#5A626E` | 3.4:1 | Units, hints. **Never for anything a judge must read.** |

### The semantic five

| Token | Hex | Means — and ONLY this | Appears |
|---|---|---|---|
| `nominal` | `#3D4451` | Healthy. Unlit grey. | Constantly, and it's the point |
| `warn` | `#F5A524` | A detector fired | Act 1 |
| `agent` | `#22D3EE` | The agent is reasoning | Act 2 |
| `critical` | `#F04438` | Money burning | Act 3 |
| `confirmed` | `#12B76A` | Ground truth confirms the agent | Act 5 — **once per session** |

**The emerald rule.** `confirmed` green appears exactly once in the entire demo, at the
moment ground truth validates the diagnosis. It is used nowhere else — not for healthy
nodes, not for success toasts, not for "connected" status. A colour a judge has not seen
for four minutes lands like a cymbal. Spend it once.

### Forbidden

- Gradients on any surface that contains a number
- More than one accent colour visible at a time (except during the Act 5 overlap)
- Colour as the *only* signal — always pair with position, shape, or a label
  (roughly 8% of men have some form of colour vision deficiency, and a judging panel is
  large enough that this is a real consideration, not a checkbox)

---

## 3. Typography

| Role | Family | Notes |
|---|---|---|
| UI | **Geist Sans** | Fallback: Inter, system-ui |
| Numerics, IDs, commands | **Geist Mono** | Every number, node ID, and shell command |

**Tabular numerals everywhere** (`font-variant-numeric: tabular-nums`). Non-tabular
digits make the cost meter jitter horizontally as it ticks, which is both ugly and
distracting at exactly the moment you want attention on it.

### Scale

| Token | px / line-height | Use |
|---|---|---|
| `micro` | 11 / 16 | Axis ticks, units. Mono only. |
| `label` | 12 / 16 | Panel labels, uppercase, `tracking-wide` |
| `body` | 13 / 20 | Evidence text, explanations |
| `body-lg` | 15 / 24 | Diagnosis explanation — a judge reads this one |
| `metric` | 22 / 28 | Secondary numbers |
| `metric-lg` | 34 / 40 | Confidence, degradation % |
| `hero` | 56 / 60 | **The cost meter. Only the cost meter.** |

Weights: 400 body, 500 labels, 600 metrics. **Nothing below 400** — thin weights
disappear on projectors.

**Projector floor: 13px.** Nothing a judge needs to read may be smaller. `micro` is
reserved for chart furniture that is decorative-by-nature.

---

## 4. Layout — instrument bento

Bento grid, but instrument-flavoured: **hairline borders, no drop shadows, no floating
cards, no rounded-everything.** Radius `8px` on panels, `4px` on inner elements. Gap
`12px`. Panels sit flush in a grid like modules in a rack.

Target 1920×1080 (projector native). Must not break at 1440×900 (your laptop).

```
┌──────────────────────────────────────────────────────────────────────┐
│ StatusBar   job · step · elapsed · scenario · conn            56px   │
├───────────────────────────────────────┬──────────────────────────────┤
│ FleetGrid                             │ DiagnosisPanel               │
│  8×8 node cells, nominal grey         │  verdict + confidence        │
│                              ~38%     │  ────────────────────────    │
├───────────────────────────────────────┤  EvidenceChain               │
│ DivergenceChart                       │   streams in, one per        │
│  suspect rank vs cohort median        │   agent tool call            │
│                              ~40%     │                    ~62%      │
├─────────────────────┬─────────────────┼──────────────────────────────┤
│ CostMeter    ~22%   │ (spacer)        │ RunbookPanel        ~38%     │
└─────────────────────┴─────────────────┴──────────────────────────────┘
        left column 62%                    right column 38%
```

**Nothing scrolls except the evidence chain.** A judge should never wonder whether
they're seeing everything. If content doesn't fit, cut content — do not add a scrollbar.

---

## 5. Motion

| Token | Duration | Easing | Use |
|---|---|---|---|
| `micro` | 120ms | `ease-out` | Hover, focus |
| `panel` | 240ms | `expo-out` | Panel state change |
| `reveal` | 600ms | `expo-out` | Act transitions |
| `beat` | 900ms | `expo-out` | The Act 5 confirmation |

`expo-out` = `cubic-bezier(0.16, 1, 0.3, 1)`. Fast start, long soft settle. It is the
single easing curve that separates expensive-feeling UI from default-feeling UI, and it
costs nothing.

Rules:

- Stagger lists at **40ms** per item. Faster reads as a glitch; slower reads as sluggish.
- Never animate `width`, `height`, `top`, or `left`. Only `transform` and `opacity`.
- Respect `prefers-reduced-motion`: reduce to opacity-only, never remove the state change
  itself.
- **Frame budget: 16ms.** Drop an effect before you drop a frame. A stutter during the
  reveal costs more than the effect was ever worth.

---

## 6. The choreography

The console is a five-act structure. Each act has a defined visual state, and the whole
design exists to make Act 5 land. Cross-reference `docs/DEMO_SCRIPT.md`.

### Act 0 — NOMINAL (0:00–0:20)
Everything grey. 64 cells breathing almost imperceptibly (a 3s opacity oscillation of
±4% — the only non-diegetic motion permitted, because "the screen is live, not frozen"
is itself information). Cost meter `$0.00` in `text-tertiary`. Diagnosis panel shows a
dim `MONITORING` state.

> The judge's takeaway must be: *this is boring, and everything is fine.* You are
> deliberately building complacency so you can break it.

### Act 1 — DETECTION (0:20–0:45)
One cell goes `warn` amber and gains a 2px ring. **Nothing else changes.** No toast, no
banner, no sound. The divergence chart's suspect line begins pulling away from the cohort
median.

> The restraint here is the design. A less confident product would flash the whole screen.

### Act 2 — REASONING (0:45–1:10)
Diagnosis panel border shifts to `agent` cyan. Evidence entries stream in one at a time
as the agent produces them — tool name, query, finding, and a ✓/✗ for whether it
supported the hypothesis. Contradicting evidence renders with a struck-through hypothesis
label.

> This panel is the answer to "is this just a wrapper?" Make it unmistakably a machine
> working, not text appearing.

### Act 3 — IMPACT (1:10–1:25)
Cost meter counts from `$0.00` to the live burn rate over 800ms, then continues ticking
in real time. `critical` red, `hero` size, mono, tabular. The projected-loss figure sits
beneath in `text-secondary`, tagged `estimated` if it is.

> This is the number they repeat to each other afterwards.

### Act 4 — ACTION (1:25–1:45)
Runbook steps stagger in at 40ms. Each shows a risk chip and, where applicable, a
copy-able command in mono. Automatable steps get a subtle execute affordance.

### Act 5 — CONFIRMATION (1:45–2:00)
Ground truth arrives. The fleet cell's ring turns `confirmed` emerald. A single badge
appears: `GROUND TRUTH — nic_degradation @ gpu-0031 — MATCH`. Time-to-detect renders
beside it.

> First and only green of the entire session. Hold on it. Say nothing for two seconds.

---

## 7. Component inventory

| Component | Purpose | Design notes |
|---|---|---|
| `StatusBar` | Job, step, elapsed, scenario, connection | Mono. Dense. Never the focus. |
| `FleetGrid` | 64 node cells | Plain divs or SVG rects. No 3D, no icons, no labels — a grid of quiet rectangles is more legible and more striking than any rack visualisation. |
| `NodeCell` | One node | 4px radius, `nominal` fill. Ring on anomaly. Tooltip on hover. |
| `DivergenceChart` | Suspect vs cohort | 2 lines only. Cohort = `text-tertiary`, suspect = `warn` → `critical`. Shaded delta band between them. No legend, no gridlines beyond a hairline baseline. |
| `DiagnosisPanel` | Verdict + confidence | Border colour carries agent state. |
| `ConfidenceArc` | Calibrated confidence | Arc, not a bar — bars read as progress. Under 50%, render `agent` cyan and label `LOW CONFIDENCE` rather than hiding it. Visible calibration is a feature. |
| `EvidenceChain` | The reasoning | The only scrolling element. Auto-scroll to newest, with a vertical connector line between entries. |
| `CostMeter` | The number | `hero` mono. Odometer-style digit transitions, not a re-render. |
| `RunbookPanel` | The action | Numbered, risk chips, mono commands. |
| `GroundTruthBadge` | Act 5 | Appears once. |
| `ScenarioPicker` | Demo control | Tucked in the status bar. Small. Must not look like a toy. |

---

## 8. Accessibility & projector constraints

Non-negotiable, and each one has a failure mode attached:

- Body contrast ≥ **7:1** — projectors wash out; laptop-tested contrast is a lie
- No pure `#000000` — crushes to a black hole with no panel edges
- No font weight below 400 — thin strokes vanish
- No text under 13px that matters
- Colour never the sole signal — pair with ring, position, or label
- No blur or translucency over numeric data — **this is the glassmorphism rejection**
- Full keyboard reachability for the demo path (you may have to drive it one-handed
  while talking)
- `prefers-reduced-motion` honoured

---

## 9. Rejected, and why

Recorded so nobody re-litigates this at 2am on the last night.

| Rejected | Reason |
|---|---|
| **Glassmorphism** | Frosted translucency over dense numerics destroys the contrast the demo depends on. Beautiful on a laptop, illegible in row three. |
| **Aurora / mesh gradients** | Same contrast problem, plus animated background gradients compete with the one element that should have attention. |
| **Apple VisionOS** | A spatial idiom for floating panels; the opposite of the data density an ops console needs. |
| **React Three Fiber / Drei / Spline** | 10–15h, bundle weight, frame-drop risk, and a 3D GPU rack reads to a datacenter audience as decoration substituting for substance. |
| **Aceternity / Magic UI** | Landing-page components — spotlight cards, meteors, sparkles. Would make the tool look like a product launch, not an instrument. |
| **GSAP** | Redundant with Motion. Two animation libraries is a debugging tax you pay on the worst possible night. |
| **Lenis** | Nothing scrolls. |
| **Rive** | No character animation anywhere in this product. |
| **Tremor** | Built for business KPI cards, not 60×-speed streaming telemetry. |

**What we kept from the original list:** shadcn/ui, Radix, Motion, Lucide, Geist, bento
grid, dark palette, and a noise texture at 3% opacity (which earns its place — it kills
banding on large dark surfaces and reads as instrument grain).

**The general principle:** every one of the rejected items is designed to make an
*empty* page feel impressive. Our page is not empty. It is full of live data, and the
data is the thing that should impress. Effects that compete with it are net negative,
however good they look in isolation.
