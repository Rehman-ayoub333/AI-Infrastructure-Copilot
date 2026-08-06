# Module specifications

Every module a coding agent will implement. Each entry is a contract.

**Reading order for implementation:** M-01 → M-02 → M-03 → M-04 → M-05 → M-06 → M-07 → M-08 →
M-09 → M-10 → M-11 → M-12.

Legend — **P0** demo fails without it · **P1** demo is weak · **P2** if time.

---

## M-01 · `copilot.models` — data contract · P0

**Purpose** Define every shape crossing a module boundary. Single source of truth.

**Responsibilities**
1. Metric vocabulary — only columns that exist in the trace.
2. Fault vocabulary — only classes with evidence.
3. `AnomalyClass` (SILENT/LOUD) so the benchmark can split results.
4. Constraint enforcement at construction (`score`, `confidence` ∈ [0,1]).
5. `IncidentLabel` with mandatory `derived` + `derivation_method`.

**Inputs** none. **Outputs** pydantic v2 types.
**Dependencies** pydantic only. **Nothing may import a shape from anywhere else.**

**Internal workflow** Declarative. `TelemetrySample` is frozen.

**Failure cases**
- A module inventing a parallel dict shape → forbidden; add a model.
- Adding a `Metric` with no source column → violates CLAUDE.md rule 0.

**Future** Add `Substrate` enum if a third source appears. Version the contract if the console
is ever decoupled.

---

## M-02 · `copilot.config` — tunables · P0

**Purpose** Every threshold, price, and window size, each with unit and derivation.

**Responsibilities** pydantic-settings from env; cached singleton; **no magic numbers elsewhere**.

**Inputs** `.env`, environment. **Outputs** `Settings`.
**Dependencies** pydantic-settings.

**Internal workflow** `get_settings()` is `lru_cache`d. Import it; never construct `Settings`.

**Critical values** (all from `VALIDATION_REPORT.md`, do not tune by feel)

| Field | Value | Source |
|---|---|---|
| `straggler_delta_pct` | 5.0 | D-22 — the primary rule |
| `straggler_baseline_windows` | 10 | D-22 |
| `straggler_persistence_windows` | 3 | D-20 |
| `straggler_min_divergence_pct` | 8.0 | sanity gate only |
| `loud_transient_multiplier` | 1.5 | job_1 w6 |
| `window_size_s` | 120 | ~12 samples/worker |
| `min_ranks_for_cohort` | 4 | D-23 |
| `min_variance_for_window` | 1e-6 | D-23, job_2 w0 constant tail |

**Failure cases** Env var typo silently uses default → log the resolved config at startup.

**Future** Per-substrate config namespaces if B needs different windows.

---

## M-03 · `copilot.store` — DuckDB access · P0

**Purpose** The only module that opens a database connection.

**Responsibilities**
1. Own the schema (`SYSTEM_DESIGN.md` §6).
2. Bulk-insert Substrate A samples.
3. Register Substrate B Parquet files as views.
4. Windowed queries; per-worker cohort statistics (median + MAD).
5. The `attribution` view.

**Inputs** `Settings`, Parquet paths, `Iterable[TelemetrySample]`.
**Outputs** `Window`, cohort stats dicts, attribution rows.
**Dependencies** M-01, M-02, duckdb.

**Internal workflow**
1. `__init__` → connect, create schema, register Parquet views, create `attribution` view.
2. `insert_samples` → batch via Arrow, never row-at-a-time.
3. `window(job_id, start, end)` → **half-open `[start, end)`** so overlapping windows never
   double-count.
4. `cohort_stats` → **median and MAD**, never mean/stdev.

**Failure cases**
- Row-at-a-time insert → collapses at 60× replay. Batch.
- Parquet missing → fail fast with the expected path.
- Orphan `worker_name` in the attribution join → assert zero; a silent drop biases every
  co-location statistic.
- Joining on `inst_id` → **it is a job id**; fans out silently.

**Future** Materialise `attribution` if profiling demands it. Partition Substrate B by machine.

---

## M-04 · `copilot.replay` — substrate adapters + clock · P0

**Purpose** Turn source files into a paced `TelemetrySample` stream.

**Submodules**

| File | Role |
|---|---|
| `adapters/minibatch.py` | Substrate A. `job_N_norm.csv` (**has header row**) |
| `adapters/pai.py` | Substrate B. Main trace (**no header row**; names from `.header`) |
| `engine.py` | Virtual clock. **Only module allowed to call `time.time()`** |
| `cli.py` | `make replay JOB=job_1` |

**Inputs** dataset paths, `job` id, speed, seed.
**Outputs** `Iterator[TelemetrySample]` (sync) / `AsyncIterator` (paced); `list[IncidentLabel]`.
**Dependencies** M-01, M-02, pandas/pyarrow.

**Internal workflow (A)**
1. `read_csv` with header; rename to canonical columns.
2. Melt → `TelemetrySample(ts=time, rank=worker, metric=ITERATION_TIME_NORM, value=batch_time_norm)`.
3. Sort by `ts`, then `rank`.
4. **Assert per-timestamp cohort size ≥ 1 and record it — do NOT assert a fixed cohort.**
5. Yield paced by `ReplayClock`.

**Internal workflow (B)**
1. Read column names from `<table>.header`.
2. `read_csv_auto(..., header=false, names=[...])` via DuckDB → Parquet.
3. Filter `task_name='worker'`, `cap_gpu>0`, `gpu_wrk_util>0`.
4. Emit per-task instance-duration cohorts.

**Failure cases**
- **Sharing a loader between A and B** — A has headers, B does not. Separate functions.
- Treating `time` as an iteration index — it is **wall-clock seconds** (D-19).
- Assuming a fixed cohort — job_2 is **ragged** (D-23).
- `pd.read_csv` on a multi-GB file → stream via DuckDB.

**Future** `cluster-trace-gpu-v2023` adapter. Live DCGM adapter behind the same interface.

---

## M-05 · `copilot.detect.divergence` — measurement · P0

**Purpose** Per-window, per-worker divergence from the cohort median. **Measurement only.**

**Inputs** `Window`. **Outputs** `dict[rank, divergence_pct]`, `dict[rank, modified_z]`.
**Dependencies** M-01, M-02, numpy. **NO LLM. NO network.**

**Internal workflow**
1. Group `ITERATION_TIME_NORM` by rank; per-rank median in window.
2. Drop ranks with in-window variance < `min_variance_for_window`.
3. **Recount ranks present this window.** If < `min_ranks_for_cohort` → return `{}`.
4. `cohort_median = median(rank_medians)`; `mad = median(|rank_median − cohort_median|)`.
5. `divergence_pct = (rank_median − cohort_median) / cohort_median × 100`.
6. `modified_z = 0.6745 × (x − median) / mad`; guard `mad == 0` → return `{}`.

**Why median/MAD** With one bad worker in ten, mean and stdev are both dragged by the outlier
being measured, systematically understating it. A mean-based implementation is a **bug**.

**Why recompute the median every window** The cohort drifts (471 → 418 across job_1). A worker
that fails to drift with it is anomalous although its absolute value never looks unusual.

**Failure cases** Division by zero on uniform cohort · fixed-cohort assumption · using mean.

**Future** Weighted cohort median by GPU allocation (`gpu` column varies: 20/25/50 %).

---

## M-06 · `copilot.detect.persistence` — decision · P0

**Purpose** Decide which divergences are real. **The module the whole project turns on.**

**Inputs** `window_ts`, `dict[rank, divergence_pct]`, cohort median.
**Outputs** `list[Anomaly]`. **Dependencies** M-01, M-02, M-05.

**Internal workflow**

*Phase 1 — baseline* (first `straggler_baseline_windows` windows): collect divergences, emit
nothing. At phase end, `baseline_i = median(collected_i)`. **Median, not mean** — a transient
during baseline would otherwise poison the reference.

*Phase 2 — detection*, per worker:
```
delta = divergence − baseline_i
if delta > straggler_delta_pct AND divergence > straggler_min_divergence_pct:
    run_length += 1;  if run_length == 1: run_start_ts = window_ts
    if run_length >= persistence_windows and not emitted:
        emit SILENT_STRAGGLER(onset_ts=run_start_ts); emitted = True
else:
    run_length = 0; run_start_ts = None; emitted = False
```
*Loud transient*, independent: any sample > `loud_transient_multiplier` × cohort median →
emit `AnomalyClass.LOUD` immediately. Baseline-independent by design.

**Why delta-from-own-baseline** Measured (`VALIDATION_REPORT.md` §3): job_2 worker 5 sits at
+8–9 % for the *entire* run. Absolute-level rules flag it **on the negative control**. It is not
degrading; it is stably slow. Level does not separate; **change** does.

**Acceptance** job_1 w0 → SILENT, onset ∈ [500,1100] · job_1 w6 → LOUD ≈1800–1950 ·
job_1 w1 → **nothing** · job_2 → **zero anomalies for the whole run**.

**Failure cases**
- `onset_ts` set to the conclusion window rather than run start → **flatters our own TTD**.
- Re-emitting every window → floods console, inflates detection count. Use `emitted`.
- Baseline never established (job shorter than baseline window) → abstain, log.

**Future** Online changepoint (CUSUM/BOCPD) to remove the fixed baseline window and its
declared limitation.

---

## M-07 · `copilot.detect.pipeline` — orchestration · P0

**Purpose** Wire M-05 → M-06; rank and dedupe.
**Inputs** `Window`. **Outputs** `list[Anomaly]` sorted by score desc.
**Dependencies** M-05, M-06.

**Internal workflow** Divergence → persistence → sort. Injectable components so tests can drive
the scorer with synthetic divergence sequences — the only sane way to test persistence logic.

**Failure cases** Hidden state between runs → `reset()` must clear baselines.

---

## M-08 · `copilot.attribution` — Substrate B context · P0

**Purpose** For a suspect instance, assemble the real causal context. **This is what makes
root-cause analysis founded rather than illustrative.**

**Inputs** `worker_name` or (`machine`, time range).
**Outputs** `AttributionContext` — co-location count, load, iowait, GPU-sharing peers,
plan-vs-actual, `gpu_type`.
**Dependencies** M-01, M-03.

**Internal workflow**
1. Resolve instance → `machine` via `pai_instance_table`.
2. Join `sensor` (gpu_name, gpu_wrk_util), `machine_metric` (num_worker, load_1, iowait),
   `machine_spec` (gpu_type, cap_gpu) — **all on `worker_name` / `machine`**.
3. Peers: same `machine`, overlapping lifetime → co-location.
4. Peers: same `machine` **and** `gpu_name` → GPU sharing.
5. `plan_gpu` vs `gpu_wrk_util` → resource mismatch.

**Failure cases**
- Joining on `inst_id` → job id, fans out.
- Not filtering `cap_gpu > 0` → CPU-only machines pollute results.
- Not filtering `gpu_wrk_util > 0` → zeros poison medians.
- Asserting a link to a Substrate A worker → **forbidden**; tag `provenance`.

**Future** Machine health scoring across time; repeat-offender machine ranking.

---

## M-09 · `copilot.agent` — diagnosis · P0

Full spec: **`AI_AGENT_DESIGN.md`**. Summary contract only here.

**Inputs** `Anomaly`, `Store`. **Outputs** `Diagnosis` with populated `evidence`.
**Dependencies** M-01, M-02, M-03, M-08, anthropic.

**Failure cases** concluding without tool calls · exceeding call budget · post-processing
confidence upward · asserting a cross-substrate link · raising to caller.

---

## M-10 · `copilot.economics` — cost · P0

**Purpose** Convert measured degradation to dollars.

**Inputs** `Anomaly`, cohort size, duration, `AttributionContext`.
**Outputs** `CostImpact`. **Dependencies** M-01, M-02.

**⚠️ THE UNIT IS GPU-HOURS, NOT DOLLARS — CHANGED AT T-27.** This spec said dollars, and the
price it depended on was never sourced: `DATA_ANALYSIS.md` B-07 read "still a placeholder;
cite one" from the first pass to this one, while `config.py` shipped `2.50` as a default.
Rule 0 admits no exception for the number the demo most wants to be big. Wasted GPU-hours are
fully derived from the trace; dollars require a price the trace does not contain.

**Internal workflow**
- `degradation_factor` = measured divergence, clamped [0,1]. SILENT carries a *percentage*
  (`divergence_pct`); LOUD carries a *ratio* (`peak_ratio_to_cohort_median`, so `ratio − 1`).
  Reading one as the other is a silent order-of-magnitude error.
- `burn_rate_gpu_hours_per_min = cohort_size × degradation / 60` — **the whole job is
  impaired**, not one worker (synchronous training).
- Dollars are an **optional overlay**: `None` unless `usd_per_gpu_hour` is configured *with*
  `usd_per_gpu_hour_source`. `Settings` rejects a price without a source, and any figure
  derived from one sets `estimated=True`.
- **Substrate B is the source for absolute figures.** Substrate A values are normalised 0–1000
  and cannot yield wall-clock GPU-hours on their own.
- Reclaimable capacity = `plan_gpu` reserved − `gpu_wrk_util` used.

**Failure cases** Hardcoded numbers · a price with no source · >100 % degradation on screen ·
a negative meter · not flagging `estimated` for anything derived from an assumed price or
checkpoint interval.

**Future** Carbon estimate; per-`gpu_type` pricing.

---

## M-11 · `copilot.remediate` — runbook · P1

**Purpose** Turn a diagnosis into steps an operator can execute.

**Inputs** `Diagnosis`, `CostImpact`, `AttributionContext`. **Outputs** `Runbook`.

**Internal workflow** Template per fault class, populated with **real ids**. Confidence < 0.5 →
step 1 is verification, not action. `automatable=True` **only** on `risk=LOW` — asserted in
`build_runbook`, not left to template authors.

**⚠️ THE STUB'S TEMPLATES WERE FOR FAULT CLASSES THAT NO LONGER EXIST.** It specified
THERMAL_THROTTLE, NIC_DEGRADATION and ECC_STORM; the data-analysis pass deleted all three,
because the trace has no temperature, ECC or per-link network data. Implemented templates cover
the six surviving actionable classes. `UNKNOWN`/`JOB_FAILURE`/`NONE` gather evidence and take
no action — confident remediation for an unidentified fault is indistinguishable from the
evidence-derived kind, which makes it worse than none.

**Substrate discipline:** with no attribution, `culprit_node` is `None` and the runbook names
only the **job and rank**. It must never emit `kubectl cordon None`, or a machine name it
inferred — that is R-05's forbidden join wearing a shell prompt.

**Failure cases** Generic advice ("investigate the node") · automatable on a MEDIUM step ·
a command containing `None` · naming a machine without attribution.

**Future** Execute path with dry-run diff.

---

## M-12 · `copilot.api` + `orchestrator` — transport · P0

Full spec: **`BACKEND_DESIGN.md`**.

**Purpose** Sequence a run and stream it as `Envelope`s.
**Inputs** HTTP/WS. **Outputs** `Envelope` stream.
**Dependencies** all of the above.

**Failure cases** unbatched samples drown the browser · `GROUND_TRUTH` before `DIAGNOSIS`
(kills the reveal) · exception escaping to the socket.

---

## Module dependency graph

```
M-01 models ──────────────────────────────────────────┐
   ├─▶ M-02 config ──────────────────────────────────┐│
   │       └─▶ M-03 store ◀── M-04 replay            ││
   │              │   ▲                              ││
   │              │   └──────── M-08 attribution     ││
   │              │                   │              ││
   │              └─▶ M-05 divergence │              ││
   │                       └─▶ M-06 persistence      ││
   │                              └─▶ M-07 pipeline  ││
   │                                     │           ││
   │                                     ▼           ││
   │                              M-09 agent ◀───────┘│
   │                                     │            │
   │                        ┌────────────┼────────────┘
   │                        ▼            ▼
   │                 M-10 economics  M-11 remediate
   │                        └────────────┬───────────┐
   └─────────────────────────────────────▼───────────▼
                                    M-12 api/orchestrator
                                              │
                                        console/ (FE)
```

**Critical path to a demoable artifact:** M-01 → M-02 → M-03 → M-04 → M-05 → M-06 → M-07.
Everything after that is enhancement of a working core.
