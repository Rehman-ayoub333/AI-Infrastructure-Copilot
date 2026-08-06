# Data flow

**Owns:** lineage, transformations, units, and where values may legitimately change meaning.
**Companion to:** `SYSTEM_DESIGN.md` (components), `MODULE_SPECIFICATIONS.md` (contracts).

---

## 1. Substrate A — the live path

```
FILE      clusterdata/.../mini-batch-time/data/job_1_norm.csv
          ,worker,gpu,time,batch_time_norm        ← HAS a header row
          3000 rows = 10 workers × 300 timestamps
                    │
   [1] READ         │  pandas.read_csv(header=0)
                    ▼
DATAFRAME idx | worker | gpu | time | batch_time_norm
                    │
   [2] MELT         │  one row per (worker, timestamp)
                    ▼
MODEL     TelemetrySample(
              ts     = time                 SECONDS, 1 → 2988   ← wall-clock (D-19)
              rank   = worker               0–9
              metric = ITERATION_TIME_NORM
              value  = batch_time_norm      NORMALISED 0–1000, NOT ms
              job_id = "job_1")
                    │
   [3] PACE         │  ReplayClock — the ONLY time.time() in src/
                    ▼
STREAM    async iterator, ~10 samples per virtual second at speed=60
                    │
   [4] PERSIST      │  batched Arrow insert
                    ▼
DUCKDB    samples(ts, rank, job_id, metric, value)
                    │
   [5] WINDOW       │  [start, end) half-open, 120 s, stride 30 s
                    ▼
MODEL     Window(start_ts, end_ts, samples[])
                    │
   [6] MEASURE      │  per-rank median → cohort median → MAD
                    ▼
DICT      {rank: divergence_pct}            PERCENT relative to cohort median
                    │
   [7] DECIDE       │  baseline (10 windows) → delta → persistence (3 windows)
                    ▼
MODEL     Anomaly(anomaly_class, suspect_rank, onset_ts, score, context)
```

### Unit changes — the places bugs hide

| Step | Value | Unit before | Unit after | Trap |
|---|---|---|---|---|
| [2] | `time` | int index in file | **seconds** | Treating it as an iteration index (was D-18, wrong) |
| [2] | `batch_time_norm` | 0–1000 | unchanged | It is **not** milliseconds. No absolute duration may be derived. |
| [6] | divergence | — | **percent** | Ratio, so normalisation cancels — valid |
| [7] | delta | percent | **percentage points** | pp vs % confusion; delta is a difference of percentages |

**The normalisation rule:** ratios and differences of ratios are valid on Substrate A. Absolute
throughput, GPU-hours, and dollars are **not**. Anything absolute must come from Substrate B or
carry `estimated=True`.

---

## 2. Substrate B — the attribution path

```
FILES     pai_instance_table.csv   ← NO header row; names from .header
          pai_sensor_table.csv        (663M / 388M / 198M / 34M / 32K compressed)
          pai_machine_metric.csv
          pai_task_table.csv
          pai_machine_spec.csv
                    │
   [1] NAME         │  read column names from <table>.header
                    ▼
   [2] CONVERT      │  DuckDB read_csv_auto(header=false, names=[...]) → Parquet+zstd
                    │  ONE TIME. Never re-read CSV at runtime.
                    ▼
PARQUET   data/parquet/{instance,sensor,machine_metric,task,machine_spec}.parquet
                    │
   [3] FILTER       │  task_name = 'worker'      (PS ≠ worker; mixing fakes stragglers)
                    │  cap_gpu > 0               (CPU-only machines exist)
                    │  gpu_wrk_util > 0          (zeros are common; poison medians)
                    ▼
   [4] JOIN         │  instance ⋈ sensor        ON worker_name
                    │           ⋈ machine_metric ON worker_name
                    │           ⋈ machine_spec   ON machine
                    │  NEVER on inst_id — that is a JOB id
                    ▼
VIEW      attribution(worker_name, machine, gpu_name, job_name, task_name,
                      duration_s, gpu_wrk_util, plan_gpu, gpu_type,
                      machine_num_worker, machine_load_1, machine_cpu_iowait)
                    │
        ┌───────────┴────────────┐
        ▼                        ▼
   [5a] COHORT              [5b] CONTEXT
   group by (job_name,      for one suspect worker_name:
             task_name)       co-located peers  (same machine, overlapping life)
   where inst_num ≥ 4         GPU-sharing peers (same machine + gpu_name)
   duration spread →          plan vs actual
   same median/MAD +          hardware generation (MISC vs V100/T4)
   delta algorithm
        │                        │
        ▼                        ▼
   Anomaly (batch)          AttributionContext
```

**Substrate B has no time series.** `sensor` and `machine_metric` are **lifetime aggregates,
one row per instance**. The "time series" here is the *distribution of instance durations
within a task cohort* — a single number per instance. Consequence: **no onset, no
time-to-detect on Substrate B.** It contributes scale and attribution, not latency metrics.

---

## 3. Convergence — where the two substrates meet, and where they must not

```
   Substrate A Anomaly ──┐
                         ├──▶ agent/ ──▶ Diagnosis ──▶ economics ──▶ remediate ──▶ api
   Substrate B Context ──┘
```

**They meet only inside the agent's context window, and every Substrate B fact is tagged.**

```json
{ "provenance": "tier_b_cluster_context",
  "caveat": "same cluster, different jobs; not linked to the Substrate A worker" }
```

**Enforcement points**

| Where | Rule |
|---|---|
| `agent/tools.py` | Every Substrate B tool result carries `provenance` |
| `agent/prompts.py` | System prompt forbids asserting a causal link across substrates |
| Console | Substrate B panels render a visible provenance chip |
| `DEMO_SCRIPT.md` | The presenter says it out loud |

**Why this matters more than it looks.** The single most damaging question a judge can ask is
*"how do you know that was the cause?"* If the answer is a hedge, credibility drops for the
whole project. If the answer is *"we don't, and the UI says so — here's what we do know,"*
credibility rises. Design the honesty in; do not rely on remembering it under pressure.

---

## 4. Downstream lineage

```
Anomaly ──▶ agent (2–8 tool calls) ──▶ Diagnosis{fault_class, culprit, confidence, evidence[]}
                                            │
                          ┌─────────────────┴─────────────────┐
                          ▼                                   ▼
   CostImpact                                        Runbook
   degradation ← Anomaly.context (MEASURED)          steps ← template[fault_class]
   cohort_size ← Window rank count                   ids   ← Diagnosis.culprit_*
   duration    ← Substrate B (real seconds)          savings ← CostImpact.projected
   price       ← config (CITED, B-07)
   estimated   ← True if ANY input assumed
                          │                                   │
                          └───────────────┬───────────────────┘
                                          ▼
                    Envelope{type, ts, payload} ──ws──▶ console
```

## 5. Envelope sequence and payload sizes

| # | Type | Cardinality | Payload | Notes |
|---|---|---|---|---|
| 1 | `SCENARIO_START` | 1 | ~200 B | job, cohort size, duration |
| 2 | `SAMPLE` | ~300 | ~1 KB | **BATCHED per tick.** ≤20 msg/s. Droppable. |
| 3 | `ANOMALY` | 1–3 | ~800 B | never dropped |
| 4 | `DIAGNOSIS` | 1 | **~4 KB** | largest — carries the full evidence chain |
| 5 | `COST` | ~n seconds | ~400 B | ~1/s while active |
| 6 | `RUNBOOK` | 1 | ~2 KB | |
| 7 | `GROUND_TRUTH` | 1 | ~400 B | **must follow DIAGNOSIS** |
| 8 | `SCENARIO_END` | 1 | ~200 B | |

**Backpressure:** drop `SAMPLE` only. The chart is a 300-point rolling window and tolerates
gaps. Everything else is a demo beat and must arrive.

## 6. Frontend data lineage

```
Envelope ──▶ api.ts ──▶ useStream
                            │
              ┌─────────────┴──────────────┐
              ▼                            ▼
     useSampleBuffer                 store.applyEvent
     ring buffer, HARD CAP 300       nodes/anomaly/diagnosis/cost/runbook
     bucketed averaging                        │
              │                                ▼
              │                          selectAct() → 0..5  (DERIVED, never set)
              ▼                                │
     DivergenceChart                    all panels read `act`
     (fixed Y domain — a 10 %
      gap must look like 10 %)
```

**Two rules that prevent the classic bugs**

1. `SAMPLE` never enters the zustand store directly — it goes through the ring buffer. Otherwise
   thousands of state updates per second drop frames during the reveal.
2. `act` is **derived** from store state, never assigned. One source of truth for "where are we"
   means panels cannot disagree.

## 7. Determinism

| Source of nondeterminism | Control |
|---|---|
| RNG | seeded from `config.replay_seed` (1337) |
| Wall clock | only `ReplayClock`; everything else receives timestamps |
| Dict ordering | sort explicitly before any median |
| LLM sampling | `temperature=0`; fallback is fully deterministic |
| Async interleaving | single event loop; envelopes emitted in program order |

**Test:** two consecutive `make demo` runs produce byte-identical envelope logs (excluding the
LLM narrative, which is compared structurally — fault class, culprit, tool-call count).
