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

**DO NOT SAY "WORKER 0 IS CLEARLY DEGRADED." IT IS NOT, AND CLAIMING IT INVITES THE ONE
QUESTION WE CANNOT SURVIVE.** Worker 0 clears the delta gate by **0.66 pp** — 5.66 pp against a
5.0 pp trigger — and holds exactly the 3 consecutive windows required, not more. This is a
marginal case, and saying so first is far stronger than being caught at it:

> "This is a marginal detection. It clears our threshold by 0.66 percentage points and holds for
> exactly the three windows we require. That is the honest picture — and it is the point. The
> interesting stragglers are marginal. The obvious ones you already catch."

**Marginal on both axes** (`VALIDATION_REPORT` §6.4c). The second one is starker than the first:

- **Delta margin 0.66 pp** — clears the 5.0 pp trigger by 13%. A trigger of 5.7 would lose it.
- **Run headroom ZERO** — the qualifying run is exactly 3 windows against 3 required. Windows
  600/720/840 clear; window 960 (Δ +4.49 pp) does not. *One weaker window anywhere in that run
  and we detect nothing at all.*

We kept worker 0 as the hero anyway, and `VALIDATION_REPORT` §6.4d records why the alternatives
were rejected: every wider-margin candidate also trips the LOUD rule — so a threshold catches it
and demoing it would showcase the baseline's win — or is detected 39 s *after* its job ends.
Worker 0 is the only detection that is simultaneously threshold-invisible, caught with 2028 s of
runway left, and in a job with published prose to cross-check against.

**Have the threshold provenance ready, because the obvious follow-up is "so you tuned it to
fit."** The 5.0 pp trigger comes from `job_2`'s noise floor — the **control** job, the one with
no straggler in it — not from anything about worker 0:

> "The threshold was set from the control job's noise floor, before we looked at this case. Had
> we tuned it to worker 0, we'd have had a wider margin and a worthless result. Job 2's worker 5
> sits 8.5% above its cohort for the entire run and moves by −0.8 pp. Worker 0 moves by +6.6 pp.
> That is the separation the threshold is drawn from."

### 1:35–2:05 — Agent

**SAY IT IS A RECORDED RUN. In the narration, not a footnote.**

> "The agent call is pre-recorded so this runs with no network. Everything upstream of it —
> detection, timing, the benchmark — is live, and you can re-run the agent yourself with one
> command."

That sentence costs nothing and buys the room. A recording presented as live is a lie about the
one thing this project is about, and it is the easiest thing here for a judge to catch. Details
in `demo/RECORDED_RUN.md`.

Evidence chain streams in.

> "Detection is statistics — median and MAD across ten workers, cheap enough to run forever.
> The model runs after, on a different question: why. It queries the cluster, forms a
> hypothesis, and discards it when the data disagrees."

Point at the rank-1 evidence line. **Worker 1 peaks HIGHER than worker 0 — 17.1% against 14.4% —
and is still not a detection**, because its longest run is 2 windows against the 3 required. The
agent uses that to rule out hardware heterogeneity in its own words: *"a permanently-slower GPU
would show flat elevated divergence from t=0, not a step up at t=600s."*

**An agent visibly discarding its own hypothesis is the most convincing thing on screen.**

Cost meter counts up — it starts at **detection**, not at diagnosis, so it is already running
while the agent thinks. Runbook staggers in.

**The meter reads in GPU-HOURS, not dollars.** If asked why: no GPU-hour price for this hardware
is cited anywhere in the project, and wasted GPU-hours are measured directly from the trace. *"We
could have multiplied by a plausible-looking price. You'd have no way to check it, and neither
would we. Apply your own — you know your rates better than we do."*

### 2:05–2:35 — Proof

Two slides, fast.

**Slide 1 — the arithmetic**

**CORRECTED AT D-04 — the table below is the measured sweep.** The earlier version of this
table ("460 → five workers, 500 → two, 520 → one") does not reproduce against
`bench/results/phase0.json`. The measured numbers are worse for the baseline, so the correction
strengthens the slide; it is recorded here rather than quietly swapped.

| Threshold | Worker 0 fires | Healthy workers fire | Workers firing |
|---|---|---|---|
| 460 | 226× | 588× | **10 of 10** |
| 500 | 32× | 71× | 7 |
| 520 | 11× | 21× | 5 |
| 540 | **0 — missed** | 16× | 3 |

> "Worker 0's degraded values run **461 to 526**. Healthy worker 1 reaches 529, worker 2 reaches
> 545, worker 4 reaches 584 — **all nine other workers reach into the degraded worker's band.**
> No threshold separates them: below 540 you page on everything, at 540 you lose worker 0 and
> are still paging on three healthy workers. We don't ask 'is this high' — we ask 'did this
> worker change, relative to its peers and to itself'."

**Slide 1b — calibration. LEAD WITH THIS, not with accuracy.**

Five live runs of the agent on the hero case, after the tool-correctness fix:

| | measured |
|---|---|
| Reached `silent_straggler` | **3 of 5** (60%) |
| Mean stated confidence | **0.50** |
| Gap \|confidence − accuracy\| | **0.10** — inside the ±0.15 target (`AI_AGENT_DESIGN` §9) |
| Confidence range | 0.40–0.55. **Nothing was confidently wrong.** |

> "It gets this right three times in five. It also *tells you* it is about 50% sure. Its stated
> confidence matches its actual accuracy to within a tenth — so when it says 0.5, you should
> believe 0.5. An agent that is right 95% of the time and claims 100% is more dangerous than
> this one."

**This is a stronger slide than a clean accuracy number**, and it is the direct answer to "what
if it's wrong?" Two of the five runs gathered byte-identical evidence and disagreed — say that
too if pressed. The dissent is defensible: it argued worker 0 was already elevated before onset,
which is exactly the marginal-case framing above.

**Nothing on the benchmark slide depends on this.** The detector never calls a model, so
detection rate and time-to-detect are identical whichever way the agent lands.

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
