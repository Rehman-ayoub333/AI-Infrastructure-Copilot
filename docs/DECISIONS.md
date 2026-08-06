# Decisions

Every non-obvious choice, with its reasoning and what it cost. The purpose is to stop the
same argument happening twice — especially at 2am on the last night, when re-litigating a
settled decision is the most expensive thing you can do.

**To reverse a decision:** add a new entry superseding the old one. Do not edit history.

---

### D-01 · Target the compute layer, not the LLM application layer

**Decision.** The agent operates on GPU training fleets, not on LLM application traces.

**Why.** The AI Infra Summit's sponsors are AWS, Intel, Ambarella, Oracle, Qualcomm,
Broadcom, Marvell, Credo, d-Matrix, Lightmatter, Ayar Labs, Solidigm, Western Digital,
Kove, Lambda. Silicon, optics, storage, datacenters. Zero LLMOps vendors. Judges are drawn
from that pool. An application-layer devtool is their customers' customers' problem.
Separately, the LLMOps observability category contains ten funded competitors including one
at ~$800M valuation; the GPU-fleet-diagnosis category contains research papers and internal
hyperscaler tools, and no open product.

**Cost.** A steeper learning curve (DCGM, NCCL, Slurm) and no live cluster.

**Alternative rejected.** LLM application observability — scored ~3/10 on Originality
against this panel.

---

### D-02 · Statistical detection; LLM only for diagnosis

**Decision.** No LLM call anywhere in `detect/`. The agent runs only after a detector fires.

**Why.** Detection runs on every window, continuously — an LLM call per window is
unaffordable and too slow. More importantly, cross-rank statistics is a task statistics does
*better* than language models. Putting an LLM there would be worse *and* more expensive.
This is also the direct answer to "is this just a wrapper?", and explaining the restraint on
stage is worth more than the feature would have been.

**Cost.** Cannot detect genuinely novel anomaly types not covered by a detector.

---

### D-03 · Replay public traces rather than run a live cluster

**Decision.** Primary data path is replayed traces. One live GPU node is optional (FT-20).

**Why.** Real labeled incidents, deterministic and rehearsable demo, no cloud dependency, no
venue-network risk. Alibaba Cluster Trace V2 ships ~120 annotated real failure cases — the
ground truth the whole benchmark rests on.

**Cost.** Loses the "it's live!" drama. Bought back partially with the optional node.

---

### D-04 · DuckDB

**Why.** Columnar analytics over millions of telemetry rows, embedded, zero server setup,
works offline on a laptop. Postgres costs setup; pandas alone will not hold the volume;
ClickHouse is a server.

**Cost.** No multi-writer concurrency. Not needed.

---

### D-05 · Synthetic scenarios ship before real data

**Decision.** Build `replay/scenarios.py` first; real adapters are Phase 9.

**Why.** Exact ground truth, instant iteration, and a demo that cannot be blocked by a
download or a schema surprise. The headline benchmark uses real traces; the *demo* runs
synthetic for determinism — and we say so.

**Cost.** Must be transparent about which is which. That transparency is itself a credit
with this audience.

---

### D-06 · Instrument aesthetic, not glassmorphism

**Decision.** Dark, high-contrast, hairline-bordered, near-monochrome. No glass, gradients,
blur, aurora, or 3D.

**Why.** The demo is judged on a convention-centre projector from ~10 metres. Frosted
translucency over animated gradients destroys the contrast that dense numeric data needs.
It looks superb on a laptop and illegible from row three. 3D would additionally cost 10–15
hours and read as decoration substituting for substance.

**Cost.** Less immediately "wow" in a screenshot. Far better in the room.

**Full reasoning.** `docs/DESIGN.md` §9.

---

### D-07 · Nominal is unlit

**Decision.** Healthy is grey, not green. Green (`confirmed` emerald) appears exactly once
per session, at the ground-truth match.

**Why.** Painting everything green when healthy trains the eye to ignore colour, so the one
red competes with sixty-three greens. Real control rooms are dark when nominal — light means
exception. Reserving emerald for a single moment makes that moment land.

**Consequence.** The connection status dot is grey, not green. Deliberately.

---

### D-08 · Recharts with a 300-point cap, not uPlot/Tremor/ECharts

**Decision.** Solve the streaming-performance problem in the data layer via a downsampling
ring buffer, then use a conventional chart library.

**Why.** With a hard 300-point window, Recharts is comfortable and the choice of library
stops mattering. Swapping in a faster chart would have solved a problem we can simply not
have.

**Cost.** Cannot show more than 300 points. We never want to.

**Escape hatch.** If frames still drop after backend batching, the sample buffer, and 10Hz
grid throttling, swap in `uplot` behind the same `DivergenceChart` props. Not preemptively.

---

### D-09 · Zustand, not Context or Redux

**Why.** ~1KB, no provider tree, and narrow selectors are trivial — which matters because
`CostMeter` must not re-render on telemetry samples. Context would re-render the tree;
Redux is ceremony we do not need.

---

### D-10 · One WebSocket, one envelope shape

**Why.** Every project that adds a second socket or a second message format ends up with a
frontend nobody can debug on the last night. `{type, ts, payload}` and a switch statement is
enough.

**Cost.** No fine-grained subscriptions. Irrelevant at this scale.

---

### D-11 · The benchmark baseline is implemented fairly

**Decision.** Give threshold alerting sensible thresholds, a generous 600s deadline, and
credit for detecting without naming a culprit.

**Why.** A strawman baseline destroys the credibility of the entire benchmark, and this
audience has personally configured exactly this alerting in production. If we can only win
against a crippled baseline, we have not won — and it is better to find that out now than
in Q&A.

---

### D-12 · Ground truth is emitted after diagnosis

**Why.** The reveal only works if the agent's answer arrives before the confirmation. It is
a demo-choreography requirement encoded as an API guarantee, and asserted in
`tests/test_api.py` so a refactor cannot silently break it.

---

### D-13 · The chart's Y axis is pinned, not auto-scaled

**Decision.** Fix the Y domain around the cohort median with generous padding.

**Why.** Auto-scaling makes a 4% divergence fill the panel and look enormous. A judge who
reads charts will call that misleading, and they would be right. The entire pitch is that
4% is *simultaneously* invisible to thresholds and worth $312/minute. Inflating it destroys
the argument it was meant to support.

---

### D-14 · Confidence is calibrated and never rounded up

**Decision.** Show the agent's real confidence, including when it is low, with a
`LOW CONFIDENCE` label rather than de-emphasis.

**Why.** It is the answer to "what if the agent is wrong?" A well-calibrated wrong answer
survives the room; an overconfident wrong answer does not. Visible calibration is a feature.

---

### D-16 · Two-tier data architecture — supersedes part of D-03

**Decision.** Detection runs on `mini-batch-time/` (real per-iteration, per-worker time
series). Attribution and cost run on the main PAI trace (per-instance aggregates). The two
tiers are kept separate and are never presented as joined.

**Why.** Analysis of the actual dataset (`docs/DATA_ANALYSIS.md`) established that
`pai_sensor_table` and `pai_machine_metric` are **lifetime aggregates, one row per instance** —
there is no time-series telemetry in the main trace. Our replay/detect design requires a time
series. `mini-batch-time/job_N_norm.csv` supplies exactly that, with published straggler
ground truth. The two releases share no join key, so connecting them would be fabrication.

**Cost.** Only 4 detailed straggler jobs plus 100 CoV jobs. Narrower than hoped, and it forces
an explicit caveat on stage.

---

### D-17 · Fault vocabulary restricted to what the data evidences

**Decision.** Deleted `THERMAL_THROTTLE`, `ECC_STORM`, `NVLINK_FAULT`; demoted
`NIC_DEGRADATION`. Added `COLOCATION_INTERFERENCE`, `GPU_SHARE_CONTENTION`,
`RESOURCE_MISMATCH`, `HARDWARE_HETEROGENEITY`.

**Why.** The trace has no temperature, ECC, NVLink, PCIe, or collective-latency column. Not
sparse — absent. This is the NSDI '22 dataset, and an AI Infra Summit audience is exactly the
population most likely to contain someone who has worked with it. Overclaiming would cost more
than the features were worth.

**Upside.** `machine_num_worker` makes genuine causal attribution possible — distinguishing
"oversubscribed host" from "old GPU generation" is a real diagnosis, measured rather than
simulated. The replacement vocabulary is more defensible than the one it replaces.

---

### D-18 · ~~Iteration index is the time axis in Tier A~~ — **SUPERSEDED by D-19**

Claimed `time` was an iteration index. **Wrong.** `figures/job1.png` labels its x-axis
*"Seconds from beginning."* Kept here as a record of the error.

---

### D-19 · The time axis is wall-clock seconds — supersedes D-18

**Decision.** Treat `time` in `job_N_norm.csv` as **wall-clock seconds**.

**Why.** Confirmed from the published figure's axis label. `job_1` spans 1 → 2,988 s, sampled
every ~10 s — roughly 50 minutes of real training.

**Upside.** The cost model can use real elapsed time. Only `batch_time_norm` (0–1000) remains
normalised, so absolute-throughput claims still need `estimated=True`, but duration does not.

---

### D-20 · Persistence, not magnitude, is the straggler discriminator

**Decision.** Silent-straggler classification requires divergence sustained over
≥ `straggler_persistence_windows` (3). Score weights **persistence × magnitude**.

**Why — measured, in `VALIDATION.md` §4.** In `job_1`, worker 1 peaks at **+14.7 %** above the
cohort median at t=501 while healthy — a single-window transient. Worker 0 sits at **~+10 %**
for ~2,500 s and is the real degradation. **A magnitude-only detector ranks worker 1 first —
exactly backwards.** Persistence separates them; magnitude cannot.

**Cost.** Detection is delayed by ≥3 windows (~6 min at 120 s windows). Acceptable against a
baseline that never detects it at all.

---

### D-24 · Windowing is part of the algorithm, not an implementation detail

**Decision.** Divergence is computed on **non-overlapping 120 s windows** using a per-worker
median inside each window. `window_stride_s` changed 30 → 120. `straggler_baseline_windows`
changed 10 → 5.

**Why — the Phase 0 gate run.** The gate script computed divergence per raw 10 s sample, so
"3 consecutive windows" meant **30 seconds, not 360**. Two consequences, both false:

- job_2 worker 5 fired on a **40-second transient** (4 samples at 18.6 / 18.4 / 21.1 / 15.9 %)
  against a flat cohort median. Its actual delta-from-baseline is **−0.08 pp** — D-22 was
  working perfectly; the gate was measuring something else.
- job_1 worker 1 also fired, breaking acceptance case 3.

A 120 s window median absorbs a 4-sample blip. Windowing is not a performance knob — **it is
the low-pass filter that makes "sustained" mean sustained.**

**Non-overlapping (stride == size).** With stride 30 and size 120, adjacent windows share 75 %
of their samples, so "N consecutive windows" is heavily correlated and a much weaker persistence
signal. Non-overlapping makes the rule mean what it says.

**Baseline 10 → 5.** 10 × 120 s = 1200 s = **40 %** of job_1's 2988 s run, spanning worker 0's
onset at t ≈ 500–1100. The baseline absorbed the degradation it was meant to measure against
(baseline 7.43 %, post 8.23 %, **delta 0.80 pp** vs a 5.0 pp trigger). **The specified config
could not detect its own hero case.** Five windows gives ~60 samples per worker for the baseline
median — statistically ample; ten was conservatism with a real cost.

**Cost.** Detection granularity is 120 s; minimum time-to-detect after onset is ~360 s. And the
declared limitation sharpens: **we detect degradation beginning after roughly the first 600 s of
a run.** Both are acceptable against a baseline that never detects the silent case at all — but
both must be stated, not glossed.

**Rejected: rolling/online changepoint (CUSUM, BOCPD).** More correct, removes the fixed-baseline
limitation entirely, and is the right long-term answer. Too much new failure surface for a
hackathon with a validated core claim. Moved to future work.

**Process note.** This was caught by an implementer cross-checking a config comment ("~20 % of
the run") against arithmetic and finding it was 40 %. The gate did its job.

---

### D-22 · Detect change from a worker's own baseline, not absolute level

**Decision.** A silent straggler is a worker whose divergence **rises ≥5 pp above its own
established baseline** and stays there for ≥3 consecutive windows. Absolute divergence is
retained only as a sanity gate.

**Why — V-02 failed.** `docs/VALIDATION_REPORT.md` §3. Under the previous rule (absolute
divergence > 8 % sustained), **`job_2` worker 5 is flagged as a straggler on the negative
control job.** Measured: worker 5 sits at +9.1 %, +5.5 %, +9.1 %, +8.3 % across the run. It is
not degrading — it has *always* been ~8–9 % slower than its peers.

The discriminator is not level, it is **change**:

| | baseline | later | delta | fires? |
|---|---|---|---|---|
| job_1 w0 — real straggler | +1.5 % | +10.5 % | **+9.0 pp** | yes ✔ |
| job_2 w5 — stably slow | +9.1 % | +8.3 % | **−0.8 pp** | no ✔ |
| job_1 w1 — healthy transient | +8.0 % | +14.7 %, 1 window | +6.7 pp | no (persistence) ✔ |

**Rejected alternative: adaptive per-job floor.** It would suppress worker 5, but for the wrong
reason, and it would raise the floor on any heterogeneous job — hiding real stragglers in
exactly the noisy jobs where they matter most. Patching the symptom.

**Cost — declared on stage.** A worker already degraded at t=0 has its degradation baked into
its baseline and will not be detected. Honest price for eliminating a whole false-positive
class. A tool that cries wolf gets muted.

**The story is better too:** *"We don't page you about the worker that has always been slow.
We page you about the one that changed."*

---

### D-23 · Cohorts are ragged; recount every window

**Decision.** Count present ranks per window and abstain below `min_ranks_for_cohort`. Never
assume a fixed cohort size for a whole job. Skip workers with near-zero in-window variance.

**Why — measured.** `job_2_norm.csv` has 2,403 data rows (not divisible by 10). Its tail shows
**only worker 0 continuing past t≈2400, at a constant value of 710** — padding or a held value,
not telemetry. A fixed-cohort assumption would have produced confusing failures on day one, and
constant series drag MAD toward zero, generating spurious z-scores.

---

### D-21 · The demo hero is worker 0, not worker 6

**Decision.** The demo features `job_1` **worker 0** (silent, +10 %, persistent). Worker 6 is
shown as the baseline's fair win.

**Why.** The dataset README says *"Straggler (worker 6) emerges in the middle of the
training."* Following it would have been a serious mistake: worker 6's anomaly is a **>2×
transient spike to the scale ceiling**, which any static threshold catches trivially.
Demoing it would have proved threshold alerting works fine — the opposite of our argument.
Worker 0's degraded values (462–489) sit *inside* the range healthy workers legitimately reach
(worker 1 touches 523), so no threshold separates it. See `VALIDATION.md` §2–3.

**Consequence.** The benchmark reports **two classes** and concedes the loud one to the
baseline. A conceded class is more credible than a clean sweep, and it pre-empts the obvious
challenge.

---

### D-15 · `estimated` and `used_fallback` are always visible

**Why.** Being visibly careful about which numbers are measured and which are assumed earns
more credit with an infrastructure audience than a bigger number does. A judge who finds a
hidden assumption discounts everything else on screen.
