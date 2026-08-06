# Features — functionality and success criteria

**Rebuilt against the real dataset.** Every feature here is backed by columns that exist in the
Alibaba GPU Trace v2020. Evidence: `docs/DATA_ANALYSIS.md`, thresholds: `docs/VALIDATION.md`.

**How to read this.** Each feature has: what it does (numbered, so tasks and tests can cite a
line) · success criteria (measurable, binary) · verified by (the exact command) · depends on ·
failure mode.

Priority: **P0** = demo fails without it · **P1** = demo is weak without it · **P2** = if time.

---

## Removed in the data-analysis pass

| Removed | Why |
|---|---|
| Thermal drift detection | No temperature column exists in the trace |
| ECC storm detection | No ECC column exists |
| NVLink fault detection | No NVLink column exists |
| Collective/NCCL latency detection | No collective latency column exists |
| NIC degradation diagnosis | Only lifetime byte totals — no latency, no per-link data |
| Philly dataset adapter | Unnecessary; we have a working primary source |
| Synthetic-only scenario suite | Demoted to P2 — real data now carries the demo |

Do not reintroduce these. See `DECISIONS.md` D-17.

---

## Feature index

| ID | Feature | Priority | Tier |
|---|---|---|---|
| FT-01 | Data contract | P0 | — |
| FT-02 | Telemetry store | P0 | — |
| FT-03 | Mini-batch replay engine | P0 | A |
| FT-04 | Cohort divergence detector | P0 | A |
| FT-05 | Persistence scorer | P0 | A |
| FT-06 | Label derivation | P0 | A |
| FT-07 | Threshold baseline + sweep | P0 | A |
| FT-08 | Benchmark harness | P0 | A |
| FT-09 | Attribution context builder | P0 | B |
| FT-10 | Diagnosis agent | P0 | B |
| FT-11 | Offline fallback | P0 | — |
| FT-12 | Cost model | P0 | A+B |
| FT-13 | Remediation runbook | P1 | B |
| FT-14 | Streaming API | P0 | — |
| FT-15 | Operator console | P0 | — |
| FT-16 | Headless replay CLI | P0 | — |
| FT-17 | Demo runner | P0 | — |
| FT-18 | CoV corpus expansion | P1 | A |
| FT-19 | Tier B duration-spread detector | P2 | B |
| FT-20 | Dev dataset generator | P1 | B |

---

## FT-01 · Data contract — P0

1. Defines all cross-boundary shapes in `models.py`.
2. Metric vocabulary: **only columns that exist** (see `models.py::Metric`).
3. Fault vocabulary: **only classes with evidence** (see `models.py::FaultClass`).
4. `TelemetrySample` immutable; constraints enforced at construction.

**Success criteria**

- [ ] Every `Metric` member maps to a named source column, documented inline
- [ ] Every `FaultClass` member has an evidence column listed in `DATA_ANALYSIS.md` §5
- [ ] `Anomaly(score=1.5)` raises `ValidationError`
- [ ] Mutating a `TelemetrySample` raises
- [ ] **No reference to temperature, ECC, NVLink, PCIe, or collective latency anywhere in `src/`**

**Verified by** `pytest tests/test_models.py` · `grep -ri "temp\|ecc\|nvlink\|pcie\|collective" src/`

---

## FT-02 · Telemetry store — P0

1. Owns the DuckDB schema; only module opening a connection.
2. Bulk insert; windowed queries; per-worker cohort statistics.
3. Tier B: joined attribution view over instance ⋈ sensor ⋈ machine_metric ⋈ spec.

**Success criteria**

- [ ] 100k samples insert in < 1 s
- [ ] `samples_in_window` is half-open `[start, end)` — no double-count across overlaps
- [ ] `worker_cohort_stats` returns **median and MAD**, not mean and stdev
- [ ] Tier B join produces **zero orphan `worker_name`s**
- [ ] Filters `gpu_wrk_util = 0` and `cap_gpu = 0` by default (both are common — see `DATA_SOURCES.md`)

---

## FT-03 · Mini-batch replay engine — P0 · Tier A

1. Loads `job_N_norm.csv` (**has a header row**, unlike the main trace).
2. Melts to `TelemetrySample(ts=time, rank=worker, metric=ITERATION_TIME_NORM, value=batch_time_norm)`.
3. `ts` is **wall-clock seconds** — confirmed from `figures/job1.png` x-axis.
4. Streams at a configurable speed multiplier; deterministic under seed.

**Success criteria**

- [ ] `job_1_norm.csv` yields exactly **3,000 samples: 10 workers × 300 timestamps**
- [ ] `ts` spans **1 → 2,988 s**, sample interval ~10 s
- [ ] Every worker has the same timestamp set (no ragged cohorts)
- [ ] Same seed → identical stream
- [ ] All four jobs load without schema special-casing
- [ ] `time` treated as **seconds**, never as an iteration index

**Failure mode** Treating `time` as an iteration index. The cost model then silently computes nonsense.

---

## FT-04 · Cohort divergence detector — P0 · Tier A

**The headline feature.**

1. Per window, computes cohort median across the 10 workers.
2. Modified z-score via **median/MAD**, not mean/stdev.
3. Requires divergence > `straggler_min_divergence_pct` (**8.0**, calibrated in `VALIDATION.md` §4).
4. Abstains below 4 workers; guards MAD == 0.
5. Emits per-window divergence for FT-05 to aggregate.

**Success criteria**

- [ ] On `job_1`, flags **worker 0** in ≥ 80 % of windows after t≈1000 s
- [ ] Measures worker 0 divergence at **+10 % ± 3 pp** across t = 1001–2988 s
- [ ] Flags **worker 6** during t ≈ 1800–1950 s
- [ ] **Zero detections on `job_2`** (negative control) at the calibrated setting
- [ ] Does not raise when MAD == 0
- [ ] Uses median/MAD — a mean-based implementation is a **bug**
- [ ] 10-worker window evaluates in < 20 ms

**Failure mode** Mean/stdev. Worker 0 drags both statistics and understates itself.

---

## FT-05 · Persistence scorer — P0 · Tier A

**The insight the data handed us.** Magnitude alone ranks the wrong worker first.

1. Tracks per-worker divergence across consecutive windows.
2. Flags **silent straggler** only when divergence > 8 % for ≥ `straggler_persistence_windows` (**3**).
3. Flags **loud transient** on a single sample > 1.5 × cohort median.
4. Final score weights **persistence × magnitude**.
5. Onset = first window of the sustained run.

**Success criteria**

- [ ] Classifies worker 0 as `SILENT_STRAGGLER`, worker 6 as loud transient — **in the same job**
- [ ] **Does not** flag worker 1's t=501 spike (+14.7 %, single window) as a silent straggler
- [ ] Ranks worker 0 **above** worker 1 despite worker 1's higher peak magnitude
- [ ] Onset for worker 0 lands in **t ∈ [500, 1100] s**
- [ ] Zero silent-straggler classifications on `job_2`

**Failure mode** Scoring on magnitude alone. Worker 1's transient outranks worker 0's persistent degradation — the exact inversion this feature exists to prevent.

---

## FT-06 · Label derivation — P0 · Tier A

1. Derives labels by the published method (`VALIDATION.md` §5.2).
2. Cross-checks against the four README descriptions.
3. Discards contradictions and **records the disagreement**.
4. Emits `IncidentLabel` with derived onset and derivation metadata.

**Success criteria**

- [ ] Derived labels for jobs 1, 3, 4 are consistent with the README prose
- [ ] `job_2` derives **zero** labels
- [ ] Every label carries `derivation_method` and `derived=True`
- [ ] Method is documented well enough to reproduce from the doc alone
- [ ] Disagreements are logged, not silently dropped

**Failure mode** Presenting derived labels as hand-annotated ground truth. That is the overclaim that ends credibility.

---

## FT-07 · Threshold baseline + sweep — P0 · Tier A

1. Static threshold on absolute `batch_time_norm`.
2. **Sweeps 400–900** and reports the **best achievable** operating point.
3. Reports detection and false positives at that optimum.

**Success criteria**

- [ ] Sweep covers 400–900 in steps ≤ 20
- [ ] Reports the baseline's **best-case** F1, not one arbitrary threshold
- [ ] **Detects worker 6's loud transient** — the baseline must win where it deserves to
- [ ] **Fails to isolate worker 0 at every threshold** — the load-bearing result
- [ ] Reports the false positives incurred at each setting

**Failure mode** A strawman. Beating a badly-tuned baseline proves nothing, and this audience will spot it.

---

## FT-08 · Benchmark harness — P0

**The credibility artifact.**

1. Runs both systems over the corpus.
2. Scores **by class** — loud vs silent, reported separately.
3. Runs `job_2` and counts false positives for both.
4. Renders a screenshot-ready table.

**Success criteria**

- [ ] Reports detection rate **split by class**
- [ ] Reports median time-to-detect from derived onset
- [ ] Reports false positives on the negative control for both systems
- [ ] **Concedes the loud class to the baseline** where it wins
- [ ] Completes in < 3 min on Tier A
- [ ] Reports real numbers even when unflattering

---

## FT-09 · Attribution context builder — P0 · Tier B

1. Joins instance ⋈ sensor ⋈ machine_metric ⋈ spec by `worker_name` / `machine`.
2. Assembles per-instance causal context: co-location, load, iowait, GPU sharing, plan-vs-actual, GPU generation.
3. Finds co-located and GPU-sharing peers.

**Success criteria**

- [ ] Zero orphan joins
- [ ] Returns `machine_num_worker`, `machine_load_1`, `machine_cpu_iowait`, `machine_gpu`
- [ ] Identifies peers sharing `machine`, and separately sharing `machine` + `gpu_name`
- [ ] Computes `plan_gpu` vs `gpu_wrk_util` gap
- [ ] Flags `gpu_type == 'MISC'` (K40m/K80/M60)
- [ ] Excludes `cap_gpu = 0` machines
- [ ] Context assembles in < 200 ms

**Failure mode** Joining on `inst_id` instead of `worker_name`. `inst_id` is a *job* id — the join silently fans out.

---

## FT-10 · Diagnosis agent — P0 · Tier B

**The feature that answers "is this just a wrapper?"**

1. Bounded LLM tool-use loop over six real-data tools (`DATA_ANALYSIS.md` §10).
2. Hypothesise → query → evaluate → refine or conclude.
3. Records every call into `evidence`.
4. Calibrated confidence; lists ruled-out alternatives.
5. Falls through to FT-11 on any error.

**Success criteria**

- [ ] ≥ 2 tool calls before concluding; pushes back once if the model concludes early
- [ ] `evidence` non-empty, each entry with tool, query, finding, `supports_hypothesis`
- [ ] Never exceeds `agent_max_tool_calls`
- [ ] `alternatives_considered` non-empty
- [ ] Confidence never post-processed upward
- [ ] **Distinguishes `COLOCATION_INTERFERENCE` from `HARDWARE_HETEROGENEITY` using real columns**
- [ ] Any exception → fallback, `used_fallback=True`, no raise
- [ ] Completes in < 15 s

---

## FT-11 · Offline fallback — P0

1. Deterministic rule-based diagnosis when the API is unavailable.
2. `used_fallback=True`, confidence capped at 0.6.

**Success criteria**

- [ ] `make demo` completes with `ANTHROPIC_API_KEY` unset
- [ ] `make demo` completes with the network **disabled**
- [ ] Console visibly shows `OFFLINE` — never hidden

---

## FT-12 · Cost model — P0

1. `degradation_factor` measured from cohort divergence, clamped [0,1].
2. Blast radius = cohort size (synchronous training ⇒ whole job pays).
3. **Duration from real seconds** — `ts` is wall-clock (VALIDATION §1).
4. Tier B: `plan_gpu` reserved vs `gpu_wrk_util` used ⇒ reclaimable GPU-hours.
5. `estimated=True` on anything assumed.

**Success criteria**

- [ ] Zero degradation ⇒ zero burn
- [ ] Clamps at 1.0 — never renders > 100 %
- [ ] Scales linearly with cohort size
- [ ] Uses real elapsed seconds, not iteration counts
- [ ] `usd_per_gpu_hour` is a **cited** public price, not a placeholder (B-07)
- [ ] **`batch_time_norm` is normalised ⇒ any absolute-throughput claim sets `estimated=True`**
- [ ] Reports worker 0's ~10 % degradation × ~2,500 s × 10 workers as a real figure

---

## FT-13 · Remediation runbook — P1

1. Maps diagnosis to concrete steps referencing the real machine/worker id.
2. Risk + automatable flags.
3. Confidence < 0.5 ⇒ step 1 verifies rather than acts.

**Success criteria**

- [ ] No step reads "investigate the affected node" — every step names an id
- [ ] `automatable=True` only on `risk=LOW`
- [ ] Distinct runbook per fault class (avoid machine · raise `plan_gpu` · pin `gpu_type` · rebalance co-tenants)

---

## FT-14 · Streaming API — P0

1. FastAPI, one WebSocket, one envelope.
2. Batches `SAMPLE` events per tick.
3. Order: `SCENARIO_START → SAMPLE* → ANOMALY → DIAGNOSIS → COST* → RUNBOOK → GROUND_TRUTH → SCENARIO_END`.

**Success criteria**

- [ ] `GROUND_TRUTH` always after `DIAGNOSIS`
- [ ] ≤ 20 messages/sec at 60×
- [ ] Every message validates against `Envelope`
- [ ] Disconnect mid-run does not crash the server

---

## FT-15 · Operator console — P0

Spec: `DESIGN.md` + `FRONTEND.md`. Data changes only.

**Success criteria**

- [ ] Fleet grid renders **10 workers**, not 64 (real cohort size)
- [ ] Divergence chart plots worker 0 vs cohort median with a **fixed Y domain** — a 10 % gap must look like 10 %
- [ ] All six panels on one screen at 1920×1080, no scrollbar
- [ ] Frame time ≤ 16 ms
- [ ] Emerald appears exactly once
- [ ] `estimated` and `used_fallback` visibly surfaced
- [ ] Runs offline

---

## FT-16 · Headless replay CLI — P0

1. Runs one job end to end, no UI, printing a timeline.

**Success criteria**

- [ ] `make replay JOB=job_1` prints detection of **both** worker 0 and worker 6, correctly classified
- [ ] `make replay JOB=job_2` prints **zero** detections
- [ ] Shows time-to-detect against derived onset
- [ ] Completes in < 30 s

**Failure mode** Skipped in favour of the UI. Then every bug is ambiguous. **This is Milestone A.**

---

## FT-17 · Demo runner — P0

**Success criteria**

- [ ] Runs **offline**, deterministic, < 5 min
- [ ] Two consecutive runs identical
- [ ] No traceback ever reaches the terminal
- [ ] Features **worker 0**, not worker 6, as the hero (VALIDATION §7)

---

## FT-18 · CoV corpus expansion — P1

1. Melts `coefficient_variation.csv` (wide → long, drop padded empties).
2. Changepoint-detects sustained CoV elevation ⇒ candidate episodes across 100 jobs.

**Success criteria**

- [ ] Handles ragged rows (jobs have different lengths)
- [ ] Yields **[UNVERIFIED — measure]** candidate episodes
- [ ] Episodes are labelled `derived=True`, method documented

---

## FT-19 · Tier B duration-spread detector — P2

1. Per task with `inst_num ≥ 4`, computes instance-duration spread from the instance table.
2. Flags tasks with outlier instances.

**Success criteria**

- [ ] Only considers `task_name == 'worker'` (PS and worker are not comparable)
- [ ] Requires `inst_num ≥ 4`
- [ ] Attributes outliers to `machine` via FT-09

---

## FT-20 · Dev dataset generator — P1

Spec: `DATA_ANALYSIS.md` §9. **Sample by machine, never by row.**

**Success criteria**

- [ ] Output 150–250 MB, Parquet + zstd
- [ ] All §9 invariants asserted and recorded in `MANIFEST.json`
- [ ] ≥ 500 tasks with `inst_num ≥ 4` survive
- [ ] Zero orphan `worker_name`s
- [ ] `mini-batch-time/` copied whole

---

## Ship gate

- [ ] `make check` green
- [ ] `make replay` correct on all four jobs, **zero detections on job_2**
- [ ] `make bench` produces the two-class comparison table
- [ ] `make demo` offline, deterministic, < 5 min, three times consecutively
- [ ] Console renders all panels on one screen
- [ ] **VALIDATION §6 item 1 computed and confirmed across all 300 windows**
- [ ] Backup video recorded
- [ ] Submitted two hours early
