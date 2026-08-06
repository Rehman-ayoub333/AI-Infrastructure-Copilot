# Demo plan — 3 minutes

**Supersedes** `DEMO_SCRIPT.md` (5-minute version, retained as the extended cut).

Three minutes is short. **One idea, proven extremely well.** Every second not spent proving the
core claim is a second wasted.

---

## The one thing

> Two workers in the same real Alibaba training job are anomalous in opposite ways. One is loud
> and any monitoring tool catches it. One is silent, and **no threshold at any setting can find
> it.** We find it, name it, price it — and we stay quiet on the worker that has always been
> slow.

Everything below serves that sentence.

---

## Timeline

### 0:00–0:20 — Hook (talk over a static screen)

> "Real production training job. Alibaba's GPU cluster. Ten workers, fifty minutes, published
> with their NSDI paper.
>
> One worker doubles its time for two minutes — any tool catches that. A different worker
> quietly runs ten percent slow for forty minutes, and every value it reports sits inside the
> normal range. **No threshold can find it. I can show you the arithmetic.**"

Screen: cohort grid, ten workers, all grey.

### 0:20–0:50 — Baseline (the differentiator, shown not told)

Run starts. `BASELINE — 4/10 windows` on screen.

> "First it learns what normal looks like **for each worker individually**. That matters,
> because in a shared cluster some workers are just always a bit slower — different data shard,
> older GPU. Those aren't incidents. You don't page someone about them."

Point at `BaselinePanel`: worker baselines side by side.

**This 30 seconds is the highest-value segment in the demo.** It is the algorithmic insight, it
is visible on screen, and it is what a threshold system structurally cannot do.

### 0:50–1:35 — Detection

- Worker 1 spikes. **Nothing fires.** Call it out: *"a magnitude detector would page you here —
  one window, a transient. We ignore it."*
- Worker 0 crosses its own baseline and stays. Third consecutive window → it fires.
- Divergence chart: worker 0 separating from a cohort median that is itself drifting downward.

> "It's not flagging the biggest number. It's flagging the one that **changed** and **stayed
> changed**."

### 1:35–2:05 — Agent

Evidence chain streams in.

> "Detection is statistics — median and MAD across ten workers, cheap enough to run forever.
> The model runs after, on a different question: why. It queries the cluster, forms a
> hypothesis, and discards it when the data disagrees."

Point at a contradicting evidence entry. **An agent visibly discarding its own hypothesis is the
most convincing thing on screen.**

Cost meter counts up. Runbook staggers in.

### 2:05–2:35 — Proof

Two slides, fast.

**Slide 1 — the arithmetic**

| Threshold | Catches worker 0? | Also fires on healthy |
|---|---|---|
| 460 | yes | five workers |
| 500 | **no** | two workers |
| 520 | **no** | one worker |

> "Worker 0 degraded runs 462 to 489. Healthy worker 1 touches 523. **The degraded worker's
> numbers sit inside the healthy range.** No threshold separates them. We don't ask 'is this
> high' — we ask 'did this worker change, relative to its peers and to itself'."

**Slide 2 — the control**

> "We swept the baseline 400 to 900 and report its best result, not a convenient one. It wins on
> the loud spike — it should. And on the clean control job, it fires on a worker that is simply
> always slow. We stay silent. **We're not more sensitive. We're more specific.**"

### 2:35–3:00 — Close

> "Real public data, reproducible from a dataset anyone here can download. We diagnose what the
> data supports — stragglers, co-location, GPU contention. **We don't claim thermal or ECC
> faults, because this trace has no such columns.**
>
> Runs on a laptop, offline, right now."

Stop. No roadmap slide. No team slide.

---

## Cut from the 5-minute version, and why

| Cut | Reason |
|---|---|
| Business / TAM slide | Judges infer it; costs 40 s |
| "Why nobody built this" | Nice to have; the arithmetic is stronger |
| Architecture diagram | Covered verbally in the agent segment |
| Substrate B deep dive | Move to Q&A; on stage it risks the cross-substrate overclaim |

**Kept at all costs:** the baseline segment, the arithmetic slide, the control-job result.

---

## Rules

1. **Backup video recorded by day 6.** Play it if anything is uncertain.
2. **Local replay only.** Airplane mode.
3. **Fixed seed 1337.** Identical every run.
4. **Rehearse the offline path** — pull the API key, confirm the fallback is invisible.
5. **Legible at three metres.** Projectors are terrible.
6. **Rehearse aloud with a timer, three times minimum.** Three minutes is much shorter than it
   reads.

---

## Q&A preparation

| Question | Answer |
|---|---|
| "The README says worker 6 is the straggler." | It is — a loud transient any threshold catches. We found a second one it doesn't mention: worker 0, silent, persistent, threshold-invisible. |
| "Isn't this just an LLM reading logs?" | The LLM never touches detection — that's median/MAD. It answers *why*, via tool calls. |
| **"How do you know co-location caused it?"** | **We don't, and the UI says so.** Those two datasets share no join key. We show what the same cluster's data makes plausible, labelled as such. |
| "Your labels are derived by your own algorithm." | Partly, and that is circular — which is why we cross-check against the authors' descriptions, and why job_2 is a pure control with no derivation involved. |
| "Only ten workers?" | Substrate A is per-second data, for the detection proof. The main trace covers ~6,500 GPUs, for scale and attribution. |
| "This trace is from 2020." | Yes — V100, T4, K80. Best public data of its kind. The method is hardware-agnostic. |
| "Batch times are normalised." | 0–1000. Ratios and deltas are unaffected. Anything absolute is flagged estimated. |
| "What if the agent is wrong?" | Calibrated confidence and full evidence. It proposes; the operator disposes. |

**The bolded answer is the most important one in this table.** Answering it crisply and honestly
converts the sharpest possible attack into the strongest credibility signal available.

---

## Submission assets

| Asset | Notes |
|---|---|
| 3-min demo video | the reveal clip is the first 90 s |
| 20-second clip | for social / submission thumbnail |
| Metrics slide | screenshot from `make bench`, unedited |
| README | setup in ≤5 commands, verified on a clean clone |
| Repro instructions | `make validate && make bench` from the public dataset |

**The reproducibility line is rare in a hackathon and worth stating explicitly:** anyone at the
summit can download the dataset and reproduce our numbers.
