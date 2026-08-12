# Demo script — 5 minutes

Rebuilt around the real data. Every number below is measured — sources in `VALIDATION.md`.

**Our one thing:** the moment two workers in the same real Alibaba training job are shown to be
anomalous in opposite ways — one loud and trivially caught, one silent and provably
uncatchable by any threshold — and the agent names the silent one.

---

## 0:00–0:25 — The hook

Open on the data, not on yourselves.

> "This is a real distributed training job from Alibaba's production GPU cluster — ten workers,
> fifty minutes, published with their NSDI paper.
>
> One worker spikes to double its normal time for two minutes. Any monitoring system catches
> that. Ours does too — it's not interesting.
>
> A *different* worker quietly runs ten percent slow for forty minutes. Every value it reports
> is inside the normal range. **No threshold, at any setting, can find it.** We can show you
> the arithmetic."

Screen: the console, ten workers, all grey.

## 0:25–1:20 — The reveal

Let it run. Narrate lightly.

- All ten workers sitting in the same band. Boring by design.
- Around t≈500 s, worker 1 spikes to +14.7 %. **Say so out loud, and say we ignore it** — one
  window, a transient. *"A magnitude-based detector would fire here. That's a false positive."*
- From t≈1000 s, worker 0 settles ~10 % above the cohort median and stays.
- The detector fires only after **three consecutive windows**. Point at that.

> "It's not flagging the biggest number. It's flagging the one that *stays* separated from its
> peers. Worker 1 peaked higher and we correctly ignored it."

**This is the segment to record as backup first.**

## 1:20–2:00 — The arithmetic

The slide that wins the argument. Straight from `VALIDATION.md` §3.

| Threshold | Catches worker 0? | Also fires on healthy workers |
|---:|:---|:---|
| 460 | Yes | w1, w2, w4, w5, w6 — five false positives |
| 480 | Partly | w1, w2, w5, w6 |
| 500 | **No** | w1, w5 |
| 520 | **No** | w1 |

> "Worker 0's degraded values run 462 to 489. Worker 1 — perfectly healthy — touches 523.
> The degraded worker's numbers sit *inside* the healthy range. There is no threshold that
> separates them.
>
> We don't ask 'is this value high?' We ask 'is this worker persistently high relative to its
> peers right now?' The cohort median drifts from 471 down to 418 across the run. Worker 0
> doesn't follow it. **The absolute number is unremarkable. The relationship is the anomaly.**"

## 2:00–2:45 — Why it's an agent, not a prompt

> "Detection is statistics — median and MAD across ten workers. Cheap enough to run on every
> window forever, and better at this than a language model would be.
>
> The model runs *after*, on a different question: why. It queries the trace — how many jobs
> are co-located on that machine, what's the I/O wait, is this worker sharing a GPU, is it on
> a V100 or a six-year-old K80. It forms a hypothesis, tests it, discards it if the data
> disagrees. That evidence chain you watched is it working."

Point at a contradicting evidence entry. **An agent visibly discarding its own hypothesis is
the most convincing thing on screen.**

## 2:45–3:20 — The benchmark

Two classes, honestly split.

| | Threshold baseline (best case) | Copilot |
|---|---|---|
| Loud transient (w6) | **Detects** | Detects |
| Silent persistent (w0) | **Misses at every threshold**, including a per-job hindsight oracle | Detects |
| False positives on control job | **46** | **0** |
| Median time-to-detect (silent) | 6 s, on the cases it detects | **360 s** |

**On that last row: the baseline is FASTER, and it does not matter.** It fires on a single
sample, which is exactly the property that produces the 46 false alarms above it. We require 3
consecutive 120 s windows. TTD is not the claim — the baseline never detects this case at all,
so the comparison is detection versus no detection. **Minutes instead of never.**

> "We swept the baseline from 400 to 900 and are reporting its *best* result, not a
> convenient one. It wins on the loud class — it should. It cannot win on the silent class at
> any setting."

Job 2 is the negative control: the authors describe it as having no clear straggler. Show zero
detections there.

## 3:20–4:00 — Business value

> "This job wasted about ten percent of ten workers for forty minutes. Scale that to a fleet.
>
> The same trace shows jobs reserving GPU they never use — `plan_gpu` versus actual
> utilisation is right there in the data. That's reclaimable capacity, computed not estimated.
>
> First buyers are the neoclouds — Lambda, CoreWeave, Together, Nebius. They have the pain,
> the budget, and the shortest sales cycle. Several are in this building."

## 4:00–4:40 — Why nobody has built this

> "The methods live in research papers and inside four hyperscalers. There's no open,
> vendor-neutral product — everyone else's answer is locked inside their own cloud.
>
> And note what we *don't* claim. This trace has no temperature, no ECC, no NVLink counters.
> So we don't diagnose thermal faults. We diagnose what the data supports: stragglers,
> co-location interference, GPU-share contention, hardware heterogeneity. Every fault class we
> report maps to a column that exists."

**That paragraph is worth more than another feature.** This is the NSDI '22 dataset — someone
in the room has used it. Precision reads as competence.

## 4:40–5:00 — Close

> "Real production data. A silent straggler no threshold can find. The specific machine
> responsible, with the evidence. It runs on a laptop, offline, right now."

Stop. No roadmap slide, no team slide.

---

## Rules

1. **Record the backup video by day 6.** Play it if anything is uncertain.
2. **Run entirely from local replay.** Airplane mode if possible.
3. **Fixed seed.** Identical every time.
4. **Rehearse the failure path** — pull the API key, confirm the fallback is invisible.
5. **Legible from three metres.** Big, high contrast.
6. **Time it.** Rehearse aloud three times.

## Anticipated questions

| Question | Answer |
|---|---|
| "The README says worker 6 is the straggler." | It is — a loud transient any threshold catches. We found a second one it doesn't mention: worker 0, silent, persistent, threshold-invisible. Here's the arithmetic. |
| "Isn't this just an LLM reading logs?" | The LLM never touches detection. Detection is median/MAD. The model answers *why*, using tool calls against the trace. |
| "Your labels aren't hand-annotated." | Correct. They're derived by a stated method, cross-validated against the authors' own descriptions. Disagreements are logged. |
| "This trace is from 2020." | It is — V100, T4, K80. Best public data of its kind. The method is hardware-agnostic. |
| "Batch times are normalised." | Yes, 0–1000. Ratios and divergence are unaffected. The time axis is real seconds. Anything absolute is flagged estimated. |
| "Does it scale to 10k GPUs?" | Detection is O(cohort) per window and parallelises. The agent runs once per anomaly, not per sample. |
| "What if the agent is wrong?" | Calibrated confidence and full evidence. It proposes; the operator disposes. |
