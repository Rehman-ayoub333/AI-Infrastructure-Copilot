# Validation report — Phase 0

> ## Gate run #1 — result
>
> **V-02 failed. Root cause was the gate script, not the detector. Two config values
> corrected. Re-run required.**
>
> | Assertion | Result |
> |---|---|
> | job_1 w0 sustains ≥6 % divergence after t=1000 | **PASS — 7.95 %** |
> | job_2 produces zero detections | **FAIL — 1 (worker 5)** |
> | no threshold in 400–900 isolates w0 | **PASS — none** |
>
> **What fired and why it was not D-22 regressing.** job_2 worker 5, onset t=381,
> run length 4. Baseline 9.28 %, post-baseline mean 9.20 %, **delta −0.08 pp**. The
> delta rule ignored the stable-slow level exactly as designed. What tripped it was a
> **40-second transient** — four samples at 18.6 / 18.4 / 21.1 / 15.9 % against a flat
> cohort median (~820–830), worker 5 going 985 → 973 → 1000 → 950 and back down.
>
> **Root cause.** `validate_phase0.py` treated each raw 10 s sample as one window, so
> "3 consecutive windows" meant 30 s rather than 360 s. A 4-sample blip survives
> per-sample and is absorbed by a 120 s window median. The gate and the spec were two
> different detectors. job_1 worker 1 also fired under the per-sample view, breaking
> acceptance case 3 as well.
>
> **Second finding — the more valuable one.** With the *specified* config, worker 0 is
> never detected at all: 10 baseline windows × 120 s = **1200 s = 40 %** of job_1's
> 2988 s run, spanning w0's onset at t ≈ 500–1100. Baseline 7.43 %, post-baseline
> 8.23 %, **delta 0.80 pp** against a 5.0 pp trigger. The config comment claimed
> "~20 % of the run"; the arithmetic said 40 %. **The spec could not detect its own
> hero case.**
>
> **Applied** (see `DECISIONS.md` D-24):
> - `straggler_baseline_windows` 10 → **5** (1200 s → 600 s)
> - `window_stride_s` 30 → **120** (non-overlapping)
> - `validate_phase0.py` now windows at 120 s; per-sample view retained as a diagnostic
> - ASCII-only failure markers (the `✗` crashed under Windows cp1252 and hid the failure)
>
> **Also from this run:** V-04 ran — 100 jobs, **76 with a sustained episode**, 8614
> elevated windows. V-05 skipped (`duckdb` not installed) — **still blocks the Phase 3
> decision**, see §8.
>
> **Status: superseded by gate run #2 — PASSED. See §6 for the measured numbers.**

---

**Status of the original report below: superseded in part by the box above.**

**Method:** direct row-level reads from the raw dataset. `scripts/validate_phase0.py` could not
be executed — the Linux sandbox has been in "still starting" for the duration of this session
(~12 attempts). Every number below was read from the CSVs by hand, so this is a **sample, not
the population**: 7 slices of `job_1` (of 300) and 4 slices of `job_2` (of ~240).

**This is enough to fail a hypothesis, not enough to confirm one.** The failure below is
conclusive — a single counter-example suffices. The passes are provisional.

---

## Summary

| Check | Result |
|---|---|
| V-01 Worker 0 shows silent straggler behaviour | **PASS (provisional)** — 5/5 late slices |
| V-01b Anomaly stays below threshold alert levels | **PASS** — arithmetic in §2 |
| V-03 Median/MAD beats static threshold | **PASS** — no threshold isolates worker 0 |
| **V-02 job_2 control avoids false positives** | **FAIL — see §3** |
| V-02b Is adaptive per-job variance needed? | **Answered: no — something better is needed (§4)** |
| V-04/V-05 CoV corpus, Tier B counts | **NOT RUN** — needs the shell |
| V-06 Reproducible | **NOT YET** — script written, never executed |

---

## 1. V-01 — worker 0 silent straggler behaviour (provisional pass)

`job_1_norm.csv`, worker 0 divergence from cohort median:

| t (s) | 1 | 501 | 1001 | 1501 | 1851 | 2001 | 2988 |
|---|---|---|---|---|---|---|---|
| divergence | +1.0 % | +2.0 % | +12.5 % | +10.8 % | +6.5 % | +10.4 % | +10.3 % |

Normal for ~500 s, then sustained ~+10 % for the remaining ~2,500 s. Consistent with
`figures/job1.png`. **5 of 5 late slices above +6 %; 4 of 5 above +10 %.**

## 2. V-01b / V-03 — the threshold argument holds

All observed values across job_1 (excluding worker 6's spike): **383–523**.

| Threshold | Catches worker 0? | Also fires on healthy workers |
|---|---|---|
| 460 | Yes | w1, w2, w4, w5, w6 |
| 480 | Partly | w1, w2, w5, w6 |
| 500 | **No** | w1, w5 |
| 520 | **No** | w1 |

Worker 0's degraded range (462–489) sits **inside** the healthy range — worker 1 reaches 523
while healthy. **No static threshold separates them.** Cross-rank comparison does, because the
cohort median drifts 471 → 418 and worker 0 does not follow it.

---

## 3. ⛔ V-02 FAILED — the control job produces a false positive

`job_2_norm.csv` is the negative control. The README describes it as having no clear straggler.

Measured, all ten workers:

| t (s) | w0 | w1 | w2 | w3 | w4 | w5 | w6 | w7 | w8 | w9 | median |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 691 | 689 | 743 | 866 | 844 | **910** | 840 | 828 | 837 | 792 | 834.0 |
| 601 | 719 | 688 | 741 | 853 | 852 | **894** | 853 | 842 | 813 | 787 | 847.5 |
| 1201 | 715 | 694 | 755 | 844 | 841 | **921** | 843 | 855 | 846 | 798 | 844.5 |
| 1801 | 707 | 686 | 747 | 867 | 832 | **908** | 838 | 867 | 839 | 798 | 838.5 |

**Worker 5 divergence: +9.11 %, +5.49 %, +9.06 %, +8.29 %.**

Under the proposed rule — divergence > 8 % sustained ≥ 3 consecutive windows — **worker 5 is
flagged as a silent straggler on the negative control job.** Three of four sampled slices
exceed the floor.

**That is a false positive, and it invalidates the calibration.** Shipping this would mean our
headline false-positive metric is non-zero on the one job the dataset authors describe as
clean.

### Why the earlier proposal (adaptive per-job floor) is also wrong

job_2's cohort spread is genuinely wide (~26 % min-to-max), so an adaptive floor derived from
cohort variance would rise and suppress worker 5. But it would suppress it **for the wrong
reason**, and it would also raise the floor on any job that happens to be heterogeneous —
hiding real stragglers in exactly the noisy jobs where they matter most. It patches the symptom.

---

## 4. Root cause of the failure, and the correct fix

Compare the two workers:

| | job_1 worker 0 | job_2 worker 5 |
|---|---|---|
| t ≈ start | **+1.0 %** | **+9.1 %** |
| t ≈ mid | +12.5 % | +9.1 % |
| t ≈ end | +10.3 % | +8.3 % |
| Behaviour | **Was normal, became slow** | **Always slow** |

**The discriminator is not level. It is change.**

Worker 5 has *always* been ~8–9 % slower than its peers. That is a stable characteristic —
different data shard, slightly different placement, whatever. An SRE does not want a page for
it, and paging on it is precisely how monitoring tools get muted.

Worker 0 *was* at parity and *became* 10 % slower. That is a degradation **event**.

### The correction (smallest that is actually correct)

Detect divergence relative to **each worker's own established baseline**, not to an absolute
floor:

```
baseline_i   = median divergence of worker i over the baseline window
delta_i(t)   = divergence_i(t) − baseline_i
flag when    delta_i > straggler_delta_pct   for ≥ persistence_windows consecutive windows
```

Verified against all three known cases:

| Case | baseline | later | delta | Rule fires? | Correct? |
|---|---|---|---|---|---|
| job_1 w0 (real straggler) | ≈ +1.5 % | ≈ +10.5 % | **+9.0 pp** | **Yes** | ✔ |
| job_2 w5 (stable slow) | ≈ +9.1 % | ≈ +8.3 % | **−0.8 pp** | **No** | ✔ |
| job_1 w1 (healthy transient) | ≈ +8.0 % | +14.7 % (1 window) | +6.7 pp, 1 window | **No** (persistence) | ✔ |

All three resolve correctly. **This is a strictly better algorithm than the one it replaces**,
and it is a better story: *"we don't page you about the worker that has always been slow. We
page you about the one that changed."*

### Parameter changes

| Setting | Was | Now |
|---|---|---|
| `straggler_min_divergence_pct` | 8.0 (absolute) | **retained as a sanity gate only** |
| `straggler_delta_pct` | — | **5.0** (percentage points above own baseline) |
| `straggler_baseline_windows` | — | **10** (first ~20 % of the run) |
| `straggler_persistence_windows` | 3 | 3 (unchanged — still needed for w1) |

### Declared limitation

A fixed early baseline **cannot detect a worker that is already degraded at t=0.** We accept
this and state it on stage. It is the honest cost of eliminating the false-positive class, and
it is the right trade: a monitoring tool that cries wolf gets turned off.

---

## 5. Second finding — job_2 is ragged and partly degenerate

The tail of `job_2_norm.csv` (2,403 data rows, **not divisible by 10**):

```
2393,0,20,2411,710
2394,0,20,2421,710
...
2401,0,20,2486,710
```

**Only worker 0 continues past t ≈ 2400, and its value is constant at 710.**

Two consequences:

1. **Cohorts are ragged.** The adapter spec asserted every worker shares an identical timestamp
   set. That assertion **fails on job_2**. Change it: assert per-timestamp cohort size, and skip
   any timestamp with fewer than `min_ranks_for_cohort` workers.
2. **A constant series is not telemetry.** Worker 0's flat 710 tail is padding or a held value.
   Filter windows where a worker's value has zero variance — they will otherwise drag the MAD
   toward zero and produce spurious z-scores.

Neither is fatal. Both would have caused confusing bugs on day one of implementation.

---

## 6. Measured results — gate run #2 (PASS)

**Every item in this section was previously unverified. All six now have real numbers.**

```
python scripts/validate_phase0.py --data ../clusterdata --out bench/results/phase0.json
→ [PASS] All critical assertions hold. Phase 0 passed.        exit 0
```

Config: `window_size_s=120`, `window_stride_s=120` (non-overlapping), `baseline_windows=5`,
`delta=5.0 pp`, `floor=8.0 %`, `persistence=3`. Raw results: `bench/results/phase0.json`.

> **One correction was required to get here.** The script's `--baseline-windows` default was
> still `10` while `config.py` had already moved to `5` per D-24 — the script does not read
> `Settings`. It failed V-02b (*"corrected rule FAILED to detect job_1 worker 0"*) on exactly
> the baseline-poisoning arithmetic D-24 describes. Default corrected to `5`; no assertion,
> threshold, or algorithm was altered.

### 6.1 The three critical assertions

| Assertion | Required | Measured | |
|---|---|---|---|
| job_1 w0 sustains divergence after t=1000 | ≥ 6 % | **8.04 %** | **PASS** |
| job_2 detections under the corrected rule | 0 | **0** | **PASS** |
| a static threshold in 400–900 isolates w0 | none | **none** | **PASS** |

### 6.2 The four acceptance cases

| # | Case | Required | Measured | |
|---|---|---|---|---|
| 1 | job_1 w0 | `SILENT`, onset ∈ [500, 1100] | **onset t=600 s**, baseline 5.64 %, run 3 | **PASS** |
| 2 | job_1 w6 | `LOUD`, ≈ 1800–1950 | **t=1811–1881**, peak 1000 (**+135.0 %**) | **PASS** ¹ |
| 3 | job_1 w1 | nothing | **not detected** | **PASS** |
| 4 | job_2 all | zero, whole run, incl. w5 | **zero** (w5 mean +8.50 %, max +11.41 %) | **PASS** |

¹ **The gate does not cover case 2.** `validate_phase0.py` implements no LOUD path — it reserves
the per-sample view for one but never asserts on it. Case 2 was measured separately: w6 is the
**only** worker in job_1 exceeding `1.5 × cohort median`, at 6 samples t=1811–1881. job_2 fires
the LOUD rule **0 times**. This belongs in the gate — see §8c.

**Case 4 is the one that matters.** Under the old absolute-level rule job_2 still produces
**1** detection (worker 5); under the corrected rule it produces **0**. That contrast is the
D-22 slide, and both numbers now come from the same run.

### 6.3 V-01 — full divergence, all windows, all four jobs

25 windows for job_1 (was 300 raw samples), 21 for job_2, 21 for job_3, 182 for job_4 — 10
workers each. Cohort median drifts 461.0 → 450.8 across job_1.

job_1, divergence from cohort median (%):

| worker | mean | after t=1000 | max | longest run > 8 % |
|---|---|---|---|---|
| **0** | **8.24** | **8.04** | 14.35 | **5** |
| 1 | 7.53 | 7.32 | 17.14 | 4 |
| 2 | 5.67 | 5.66 | 14.58 | 2 |
| 3 | −1.77 | −0.49 | 5.03 | 0 |
| 4 | −1.33 | −2.01 | 1.52 | 0 |
| 5 | −1.33 | −1.35 | 2.31 | 0 |
| 6 | 0.90 | 1.34 | **45.75** | 1 |
| 7 | −2.10 | −1.05 | 2.90 | 0 |
| 8 | −2.74 | −1.81 | 1.04 | 0 |
| 9 | −2.44 | −1.53 | 2.40 | 0 |

Worker 0 is the only worker with a sustained run. Worker 6's 45.75 % window max is the loud
transient, and it does **not** produce a SILENT detection — the two paths stay separate, as
designed.

### 6.4 V-02 — the corrected rule across all four jobs

| job | detections | note |
|---|---|---|
| job_1 | **{0}** | w0 onset t=600, baseline 5.64 %, run 3. w1, w2, w6 correctly silent. |
| **job_2** | **{}** | the negative control. Zero. |
| job_3 | {6, 7} | both onset t=2160, delta +4.92 / +5.43 pp — unlabelled, see §8d |
| job_4 | {0, 5, 6, 7, 8} | delta up to +116 pp, runs up to 174 windows — unlabelled, see §8d |

job_2 worker 5, the case that failed run #1: mean **+8.50 %**, median **+8.56 %**, max
**+11.41 %** — stably slow across the entire run, and never flagged.

### 6.4b Detection margins — how close is each detection to not firing?

**Every detected worker across all four jobs, measured at the shipped config**
(`delta > 5.0 pp`, `floor > 8.0 %`, `persistence 3`, `baseline 5 w`). No threshold was changed
to produce this table — tuning a trigger to flatter our own hero case would be circular, since
the trigger is derived from job_2's noise floor.

`margin` is the **weakest** of the three windows in the qualifying run minus the 5.0 pp trigger:
all three must clear it, so the weakest one is the real headroom. `run` is how long the run
actually lasted; `headroom` is `run − 3`, how many windows it could have lost and still fired.

| job | w | baseline % | post-mean % | onset | Δ at onset | weakest Δ in run | **margin pp** | run | headroom | silent? |
|---|---|---|---|---|---|---|---|---|---|---|
| job_4 | 6 | 29.90 | 148.42 | 960 | +5.42 | +5.42 | **0.42** | 126 | 123 | no — also LOUD |
| **job_1** | **0** | **5.64** | **8.84** | **600** | **+5.66** | **+5.66** | **0.66** | **3** | **0** | **yes** |
| job_4 | 5 | 36.19 | 157.09 | 960 | +9.74 | +9.74 | 4.74 | 126 | 123 | no — also LOUD |
| job_4 | 7 | 59.94 | 111.58 | 960 | +15.52 | +14.63 | 9.63 | 126 | 123 | no — also LOUD |
| job_3 | 6 | −1.58 | 3.34 | 2160 | +17.80 | +15.29 | 10.29 | 3 | 0 | yes |
| job_4 | 0 | 65.62 | 57.57 | 960 | +15.47 | +15.47 | 10.47 | 3 | 0 | no — also LOUD |
| job_3 | 7 | −2.12 | 3.32 | 2160 | +16.52 | +16.52 | 11.52 | 3 | 0 | yes |
| job_4 | 8 | 52.71 | 106.26 | 960 | +20.76 | +20.76 | 15.76 | 126 | 123 | no — also LOUD |

### ⚠ 6.4c Worker 0's margin is minimal — on both axes

**job_1 worker 0 is the weakest passing case in the entire dataset bar one, and it is marginal
twice over:**

- **Delta margin 0.66 pp.** It clears the 5.0 pp trigger by 13 %. A trigger of 5.7 would lose it.
- **Run headroom zero.** The qualifying run is exactly 3 windows against a required 3. Windows
  600/720/840 clear; window 960 (Δ +4.49 pp) does not. **One weaker window anywhere in that run
  and we detect nothing at all.**

This is not a reason to move a threshold. It is a reason to know the number and say it before a
judge finds it.

### 6.4d Is there a better demo hero? — No. Keep worker 0.

Three candidates have a materially larger delta margin than w0 (10–16 pp, 15–24× its headroom).
None survives the criteria that actually matter:

| Candidate | Margin | Why it is not the hero |
|---|---|---|
| job_4 w5/w7/w8 | 4.7–15.8 pp, 126-window runs | **Not silent.** All five detected job_4 workers *also* trip the LOUD rule (peak 2.4–15× cohort median). A threshold catches them, so demoing them would showcase the baseline's win — exactly the D-21 mistake we already corrected once. |
| job_3 w6/w7 | 10.3–11.5 pp | **Detected after the job ended.** Onset t=2160, detection concludes at t=2520, but job_3's last sample is t=2481 — **39 s of negative runway**. Nothing could be done about it. Also zero run headroom, same as w0. |
| job_4 w6 | 0.42 pp | Thinner margin than w0 *and* not silent. |

Operational runway is the discriminator no other candidate has:

| Candidate | onset | detected | job ends | runway |
|---|---|---|---|---|
| **job_1 w0** | 600 | 960 | 2988 | **+2028 s — 68 % of the job still to run** |
| job_3 w6/w7 | 2160 | 2520 | 2481 | −39 s (already over) |

**Worker 0 remains the hero: it is the only detection that is simultaneously invisible to a
static threshold, caught early enough to act on, and in a job with published prose to
cross-check against.** Its thin margin is a property to state on stage — *"this is the smallest
degradation we can see, and we still see it two thirds of the way before the job ends"* — not a
weakness to engineer around. job_3 w6/w7 are the honest "large, unambiguous" example if a
second case is wanted; they are not a substitute.

### ⚠ 6.4e Two data-quality problems in the derived corpus

Both were found while building the Phase 2 benchmark. Neither is fixed by removing a label —
**deleting labels that fail to flatter us is worse than keeping one that doesn't** — so both are
recorded here and must be stated wherever corpus percentages are quoted.

**1. job_4 worker 0 is a questionable label.**

| | value |
|---|---|
| baseline divergence | **+65.62 %** |
| mean divergence after baseline | **+57.57 %** |
| delta over the whole post-baseline period | **−8.05 pp** |
| what fired | a 3-window excursion at t=960 (Δ +15.47 pp at onset) |

**Its average divergence IMPROVED across the run, and it is still labelled a degrading
straggler.** The detector is not wrong on its own terms: a genuine 3-window excursion did occur,
and the rule is "sustained change from own baseline", not "worse on average". But calling a
worker that ended up *closer* to its cohort a straggler is a claim the label does not support,
and the same pattern would read as a false positive if it appeared on the control job.

It is kept in the corpus. If asked on stage, the honest answer is: *"one of our nineteen labels
is a worker whose average improved — we count it against ourselves rather than quietly drop
it."*

**2. job_4 carries the corpus, and job_4 is not a normal job.**

| job | labels | share |
|---|---|---|
| job_1 | 2 | 11 % |
| job_2 (control) | **0** | — |
| job_3 | 2 | 11 % |
| **job_4** | **15** | **79 %** |

**15 of 19 labels come from a single job**, and that job is unlike the other three: its workers
sit **+29.9 % to +65.6 % above the cohort median at baseline** (job_1's spread at baseline is
−7.7 % to +5.6 %), its cohort median sits near 130 against job_1's ~450, and all five detected
workers *also* trip the LOUD rule.

Consequences, all of which constrain how results may be presented:

- **Any corpus-wide percentage is mostly a statement about job_4.** Report per class and per
  job (`BENCHMARK_DESIGN.md` §10), never a single blended rate.
- The 13 SILENT labels are really **1 from job_1, 2 from job_3, and 10 from job_4.**
- job_4's scale is why a single global threshold reads as a strawman, and why the benchmark's
  headline baseline is the per-job oracle instead.

**Neither note changes a threshold or removes a label.** They change what we are allowed to
claim.

### 6.5 V-03 — threshold sweep 400–900

`isolating_thresholds: []` — **no** static threshold fires on worker 0 without also firing on
healthy workers.

| threshold | w0 hits | other-worker hits | workers firing |
|---|---|---|---|
| 400 | 300 | 2620 | 10 |
| 500 | 32 | 71 | 7 |
| 600 | 0 | 7 | 1 |
| 700 | 0 | 6 | 1 |
| 900 | 0 | 1 | 1 |

Below ~520 the threshold fires on most of a healthy cohort; above it, worker 0 is invisible and
the only thing left firing is worker 6's spike — the anomaly that needed no help.

### 6.6 V-04 — CoV corpus

100 jobs · median job length 709 windows · **76 jobs with a sustained episode** · 8614 elevated
windows at `z > 2.0`, persistence 3. Corpus size is not the risk; the 76 % rate is — see §8b,
unchanged and still open.

### 6.7 V-05 — Substrate B counts (`duckdb` now installed)

| Measure | Value |
|---|---|
| **tasks, `inst_num ≥ 4` and `task_name='worker'`** | **166,515** |
| machines total / with GPU | 1,897 / 1,814 |
| status: Terminated / Failed / Running / Waiting | 885,073 / 256,762 / 115,501 / 3,714 |
| gpu_type: MISC / T4 / null / P100 / V100 / V100M32 | 696,281 / 226,923 / 217,738 / 72,732 / 28,797 / 18,579 |

**166,515 ≫ 500, so Substrate B is viable.** `RISK_ANALYSIS.md` R-01 does not fire; the
`SYSTEM_DESIGN.md` §2 dual-substrate architecture stands and Phase 3 is not cut on data grounds.

### 6.8 V-05b — data quality (D-23 confirmed)

| job | rows | ÷10 | ragged | min cohort | ts below min_ranks=4 |
|---|---|---|---|---|---|
| job_1 | 3000 | yes | no | 10 | 0 |
| **job_2** | **2402** | **no** | **yes** | **1** | **15** |
| job_3 | 2489 | no | yes | 9 | 0 |
| job_4 | 21829 | no | yes | 9 | 0 |

D-23 holds and is load-bearing: **three of four jobs are ragged**, and job_2 has 15 timestamps
with fewer than 4 workers. The adapter must assert per-timestamp cohort size and skip short
windows, not assume a fixed cohort of 10.

### 6.9 V-06 — reproducibility

The script executes end to end and exits 0. **Two consecutive runs produce byte-identical
output** (`sha256 f5a2cfcf91c0ccbe…`), so the numbers above are reproducible, not a lucky pass.

Two environment fixes were needed and are recorded so the next person does not lose the time:
`duckdb` must be installed for V-05, and output must be ASCII (the `✗` marker crashed under
Windows `cp1252`, exiting non-zero with a traceback *instead of* printing which assertion
failed — the worst possible failure mode for a gate).

---

## 8. Open items after gate run #1

### 8a. V-05 — RESOLVED in gate run #2

~~`duckdb` is not installed, so V-05 returned `{"skipped": ...}`.~~ `duckdb` is now installed
and V-05 ran. **166,515 tasks** have `inst_num ≥ 4` and `task_name='worker'` — against a
threshold of 500.

**Substrate B is viable. `RISK_ANALYSIS.md` R-01 does not fire.** The dual-substrate
architecture stands and Phase 3 attribution is not cut on data grounds. Full counts in §6.7.

### 8b. V-04's 76 % needs a second look before it becomes a corpus

100 jobs, **76 with a sustained episode**, 8614 elevated windows at `z > 2.0`.

Good news for `RISK_ANALYSIS.md` R-07 (corpus too small) — but **76 % is suspiciously high for
a straggler rate.** Two readings:

1. Stragglers really are that common in shared GPU clusters. Plausible; the AntMan paper argues
   something close to it.
2. `z > 2.0` on CoV is too permissive, and we are labelling ordinary variance as episodes.

**These have opposite consequences.** If (2), then a corpus built on these labels is mostly
noise and the benchmark numbers derived from it mean nothing.

Resolve before using the CoV corpus: sweep `z` ∈ {2, 2.5, 3, 3.5} and report the episode rate at
each. If the rate falls off sharply, 2.0 was too loose. Cross-check a handful of high-CoV jobs
by eye against the job_1 worker 0 signature.

**Until this is resolved, the CoV corpus should not be used to compute headline rates.** Jobs
1–4 remain the defensible corpus.

### 8c. Time-to-detect claims in older docs are now stale

Non-overlapping 120 s windows with 3-window persistence give a **minimum TTD of ~360 s after
onset**. Earlier drafts (`DEMO_SCRIPT.md`, `README.md`) carry a "ninety seconds instead of nine
hours" line inherited from the synthetic-scenario era.

**That number is no longer supportable and must not reach a slide.** Replace it with the
measured TTD from gate run #2. The honest framing is stronger anyway: *"minutes instead of
never"* — the baseline does not detect the silent case at any threshold, so the comparison is
detection versus no detection, not fast versus slow.

---

## 7. Verdict

**The core hypothesis survives.** Worker 0 is a real silent straggler, it is provably invisible
to any static threshold, and cross-rank statistics find it.

**The detection rule did not survive contact with the control job, and has been corrected.**
The correction is small in code and significant in principle: detect *change from a worker's own
baseline*, not *level relative to peers*.

**Do not begin Phase 1 implementation until §6 items 1–3 pass under the corrected rule.** They
are ~5 minutes of compute once the shell returns.
