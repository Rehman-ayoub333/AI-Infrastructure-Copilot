# The deck — 6 slides

**Owns:** what goes on screen and what is said over it. Timing lives in
`docs/DEMO_PLAN.md`; this is the slide content and the exact wording of the
claims.

**Six slides. No roadmap slide. No team slide.** Both were considered and both
are cut: a roadmap invites "so it isn't finished", and a team slide spends
seconds that the arithmetic needs.

---

## Rules that override any wording below

1. **Never say "worker 0 clearly degraded."** It is a marginal detection, the
   docs say so, and saying so first is the strongest move available. If a judge
   discovers the margin after you have called it obvious, everything else you
   said becomes suspect.
2. **Never quote a time-to-detect other than 360 s.** The "ninety seconds
   instead of nine hours" line is inherited from the synthetic era and is not
   supportable. The framing is **minutes instead of never** — the baseline does
   not detect the silent case at any threshold, so this is detection versus no
   detection, not fast versus slow.
3. **Say the agent segment is recorded, in the narration, not a footnote.**
4. **The cost meter reads GPU-hours, not dollars.** No price for this hardware
   is cited anywhere in the project.

---

## Slide 1 — Two anomalies, one visible

> **Real production training job. Alibaba's GPU cluster, published with their
> NSDI paper. Ten workers, fifty minutes.**
>
> One worker doubles its iteration time for two minutes. Any monitoring tool
> catches that.
>
> A different worker runs about ten percent slow for forty minutes, and every
> single value it reports sits inside the range the healthy workers also visit.
> **No threshold finds it. I can show you the arithmetic.**

**On screen:** cohort grid, ten workers, all grey. Nominal is unlit.

| | measured |
|---|---|
| Job | `job_1`, Alibaba cluster-trace-gpu-v2020, mini-batch-time |
| Cohort | 10 workers, 3000 samples, t = 1…2988 s |
| Loud anomaly | worker 6, peak **2.35×** cohort median, ~70 s |
| Silent anomaly | worker 0, **+8.7 pp** above its own baseline, sustained |

---

## Slide 2 — The arithmetic

**This is the slide the whole talk rests on.** It is the answer to "couldn't you
just alert on a threshold?", and it is measured, not argued.

### Worker 0's degraded values sit inside the healthy range

| | normalised iteration time |
|---|---|
| Worker 0, during its degraded run (t = 600–960 s) | **461 – 526** |
| Healthy worker 1, whole run | 416 – 529 |
| Healthy worker 2, whole run | 425 – 545 |
| Healthy worker 4, whole run | 382 – **584** |

> **All nine other workers reach into worker 0's degraded band.** Its worst
> value is not even the worst value on the cluster.

### So sweep every threshold, 400 to 900

| Threshold | Times worker 0 fires | Times healthy workers fire | Workers firing |
|---|---|---|---|
| 460 | 226 | 588 | **10 of 10** |
| 500 | 32 | 71 | 7 |
| 520 | 11 | 21 | 5 |
| 540 | **0 — missed entirely** | 16 | 3 |

> "Below 540 you page on every worker in the job. At 540 you stop seeing worker
> 0 at all — **and you are still paging on three healthy ones.** There is no
> value in between. `isolating_thresholds: []`."

### And it survives hindsight

The benchmark hands the threshold baseline an advantage nobody has in
production: **a per-job oracle**, tuned on each job's own labels after the fact.

> "job_1's best possible threshold, chosen knowing the answer, is 860. **It
> still misses worker 0.** You cannot tune your way to this one."

*Source: `bench/results/phase0.json` V-03; `make bench` per-job oracle block.*

---

## Slide 3 — Change, not level. And it stayed changed.

**The two-gate rule, and the case that proves each gate is load-bearing.**

### Gate 1 — delta from the worker's own baseline

> "Level does not separate these workers. **Change** does."

| | baseline | later | delta |
|---|---|---|---|
| `job_1` worker 0 — **detected** | +5.6 % | +14.4 % peak | **+8.7 pp** |
| `job_2` worker 5 — **correctly ignored** | +8.6 % | +11.4 % peak | +2.8 pp |

Worker 5 sits *higher above its cohort* than worker 0 ever does, for the entire
run, on the **negative control job**. It is not a straggler; it is stably
slower — a different data shard, an older GPU. Nobody should be paged about it.

**Where the 5.0 pp trigger came from, because the follow-up is always "so you
tuned it to fit":**

> "The threshold is the noise floor of the **control** job — the one with
> nothing wrong in it. Not from anything about worker 0. Had we tuned it to
> worker 0 we would have had a comfortable margin and a worthless result."

### Gate 2 — persistence. **This is the contrast that does the work.**

At the exact window where worker 0 fired:

| | delta at t = 840–960 s | peak delta over the run | longest run | verdict |
|---|---|---|---|---|
| worker 0 | +6.61 pp | +8.71 pp | **3 / 3** | **FIRED** |
| worker 1 | **+6.98 pp** | **+12.80 pp** | 2 / 3 | silent |

> "Worker 1's delta is **larger** than worker 0's — larger at the detection
> window, and larger at its peak. It was not flagged, and it got within **one
> window** of firing. The only thing separating them is whether it *stayed*
> changed.
>
> A magnitude detector ranks worker 1 first and gets this exactly backwards."

### Say the margin out loud, before anyone finds it

> "This is a **marginal** detection. Worker 0 clears the trigger by **0.66
> percentage points** — its weakest qualifying window is 5.66 against a 5.0
> requirement — and it holds for exactly the three windows we require, not four.
> One weaker window anywhere in that run and we detect nothing.
>
> That is the honest picture, and it is the point: **the interesting stragglers
> are marginal. The obvious ones you already catch.**"

*Windows 600 / 720 / 840 clear at +5.66, +8.71, +6.61 pp. Window 960 does not
(+4.49). Onset t = 600 s, detected t = 960 s, **TTD 360 s**.*

---

## Slide 4 — The benchmark

**Screenshot `demo/slides/metrics.html` — unedited output of `make bench`.**
Regenerate with `make metrics`. **Do not retype these numbers onto a prettier
slide.**

The three rows to point at, in this order:

| | Threshold (per-job BEST) | Copilot |
|---|---|---|
| False positives on the control job | **46** | **0** |
| Isolates worker 0? | **NO — even with hindsight** | yes |
| Median TTD, silent | 6 s | 360 s |

> "We swept the baseline 400 to 900 and report its **best** result, not a
> convenient one. It wins on time-to-detect — it fires on a single sample, so of
> course it does. **That same property is what produces 46 false alarms on the
> clean job.** We require three consecutive two-minute windows. It costs us six
> minutes and buys zero false positives.
>
> We are not more sensitive. **We are more specific.**"

**Concede immediately, without being asked:** our silent detection rate is ~100 %
**by construction** — the labels were derived by the algorithm being scored. The
evidence is not that number. The evidence is the gap, the control column, and
the fact that the dataset authors' own README agrees with our labels on 4 of 4
jobs.

---

## Slide 5 — The agent, and how sure it is

**Say this first, out loud:**

> "The agent call is **pre-recorded** so this runs with no network. Everything
> upstream of it — detection, timing, cost, the benchmark — is live and computed
> right now. You can re-run the agent yourself with one command."

**On screen:** the evidence chain streaming in, with the discarded hypothesis
highlighted.

> "Detection is statistics — median and MAD across ten workers, cheap enough to
> run forever. The model runs *after*, on a different question: **why**. It
> queries the cluster, forms a hypothesis, and throws it away when the data
> disagrees."

Point at the ruled-out line, in the model's own words:

> *"a permanently-slower GPU would show flat elevated divergence from t=0, not a
> step up at t=600 s."*

### Calibration — lead with this, not with accuracy

Five live runs against the same anomaly (`demo/RECORDED_RUN.md`):

| | measured |
|---|---|
| Reached `silent_straggler` | **3 of 5 — 60 %** |
| Mean stated confidence | **0.50** |
| Gap \|confidence − accuracy\| | **0.10** — inside the ±0.15 target, `AI_AGENT_DESIGN` §9 |
| Confidence range | 0.40 – 0.55. **Nothing was confidently wrong.** |

> "It gets this right three times in five, and it *tells you* it is about fifty
> percent sure. Its stated confidence matches its measured accuracy to within a
> tenth. **An agent that is right 95 % of the time and claims 100 % is more
> dangerous than this one.**"

**If asked "does it always say that?" — no. Three times in five, and here is the
table.** Two of the five gathered byte-identical evidence and disagreed; the
dissent argued worker 0 was already elevated before onset, which is the same
marginal-case reading slide 3 leads with. It is reasoning, not confusion.

**Nothing on slide 4 depends on any of this.** The detector never calls a model.

---

## Slide 6 — Close

> "Real public data. Reproducible: `make validate && make bench` from a dataset
> anyone in this room can download, and `make demo` runs the whole thing offline
> on a laptop in under two minutes.
>
> We diagnose what the data supports — stragglers, co-location, contention.
> **We do not claim thermal or ECC faults, because this trace has no such
> columns.**
>
> And the time-to-detect is six minutes, which is not a speed claim. The
> baseline never detects this case at all. **Minutes instead of never.**"

Stop.

---

## Provenance of every number on these slides

| Claim | Source |
|---|---|
| Value ranges 461–526, 416–529, 382–584 | `job_1_norm.csv`, direct measurement |
| Threshold sweep rows | `bench/results/phase0.json` → `V03_threshold_sweep` |
| Per-job oracle misses worker 0 at thr=860 | `make bench` → oracle block |
| Deltas +6.61 / +6.98 pp, peaks +8.71 / +12.80 pp, runs 3/3 and 2/3 | `DetectorPipeline` on `job_1`, per-window |
| Margin 0.66 pp (weakest qualifying window 5.66) | same, window t=600 |
| Onset 600 s, detected 960 s, TTD 360 s | `Anomaly.onset_ts` / `detected_ts` |
| 46 vs 0 control false positives | `make bench` |
| Calibration 0.50 vs 0.60, gap 0.10, n=5 | `demo/RECORDED_RUN.md` §3, `AI_AGENT_DESIGN` §9/§11b |
| job_2 worker 5 baseline +8.6 %, delta +2.8 pp | `DetectorPipeline` on `job_2` |
| 0.81 GPU-hours wasted | `make demo`, `economics/cost.py` |

**Two figures carried in earlier drafts do not reproduce and are not used here:**

- The old slide-1 table (`460 → five workers`, `500 → two`, `520 → one`) does
  not match the measured sweep. Ten workers fire at 460, seven at 500, five at
  520. The measured version is the stronger claim and is what slide 2 uses.
- `+5.0 pp vs +4.4 pp` for workers 1 and 0 was a live reading off the console at
  one instant, not a fixed statistic, and cannot be reproduced from a run. The
  window-level and peak figures above say the same thing and are measurable.
