# Data sources

**Superseded.** The previous version of this file described Alibaba Cluster Trace **V2**
(microservices) and claimed ~120 annotated failure cases. That was the wrong dataset. What we
actually have is `cluster-trace-gpu-v2020` — the NSDI '22 PAI GPU trace — which contains **no
annotated failure cases and no root-cause labels.**

Full analysis: **`docs/DATA_ANALYSIS.md`**. Read it before writing any adapter.

---

## Location

```
<workspace>/clusterdata/cluster-trace-gpu-v2020/
├── data/                    7 CSVs + 7 .header files   (main trace, ~6-10 GB uncompressed)
└── mini-batch-time/data/    5 CSVs                     (~10 MB) ← START HERE
```

---

## Tier A — the detection substrate (start here, <10 MB)

`mini-batch-time/` — per-worker, per-iteration mini-batch times from real PAI distributed
training jobs, released alongside the AntMan paper (OSDI '20).

| File | Shape | Ground truth (from its README) |
|---|---|---|
| `job_1_norm.csv` | 10 workers × iterations | **"Straggler (worker 6) emerges in the middle of the training"** |
| `job_2_norm.csv` | 10 workers × iterations | Stable variation, no clear straggler — **the healthy control** |
| `job_3_norm.csv` | 10 workers × iterations | Multiple stragglers |
| `job_4_norm.csv` | 10 workers × iterations | Multiple stragglers, fluctuating |
| `coefficient_variation.csv` | 100 jobs × ≤2000 iterations | Per-iteration CoV across each job's 10 workers |

**Schema — `job_N_norm.csv` (HAS a header row):**

```
,worker,gpu,time,batch_time_norm
0,0,25,1,476
```

| Column | Meaning |
|---|---|
| `worker` | 0–9. **The rank.** |
| `gpu` | GPU % allocated (25/20/50 by job) |
| `time` | **Iteration index — the time axis** |
| `batch_time_norm` | Mini-batch duration, **normalised 0–1000, NOT ms** |

**`coefficient_variation.csv`:** wide. Row = job (`job_00`…`job_99`), columns `0…1999` =
iteration, value = σ/µ across workers. Right-padded with empty cells — jobs have different
lengths. Melt wide→long and drop empties.

---

## Tier B — attribution, scale, cost

Main trace. Entity model: `Job ──* Task ──* Instance ──▶ Machine`. **An instance is a rank.**

| File | Grain | tar.gz | MVP columns |
|---|---|---|---|
| `pai_machine_spec` | machine | 32K | all — load whole |
| `pai_task_table` | task | 34M | `job_name, task_name, inst_num, status, start_time, end_time, plan_gpu, gpu_type` |
| `pai_instance_table` | instance | 663M | `job_name, task_name, worker_name, status, start_time, end_time, machine` |
| `pai_sensor_table` | instance | 388M | `worker_name, machine, gpu_name, gpu_wrk_util, cpu_usage, max_gpu_wrk_mem, read, write` |
| `pai_machine_metric` | instance | 198M | `worker_name, machine, start_time, end_time, machine_num_worker, machine_cpu_iowait, machine_load_1, machine_gpu` |
| `pai_job_table` | job | 60M | *excluded from MVP* |
| `pai_group_tag_table` | instance | 53M | *excluded — 9% workload coverage* |

**Join keys:** `job_name` (job→task), `job_name`+`task_name` (task→instance),
`worker_name` (instance→sensor, instance→machine_metric), `machine` (→spec).

---

## Gotchas — every one of these will bite

1. **Main-trace CSVs have NO header row.** Column names live in the separate `.header` files.
   Use `header=None, names=[...]`. **`mini-batch-time` CSVs DO have headers.** This
   inconsistency is the single most likely source of a silent wrong-column bug.
2. **`inst_id` is a JOB id, not an instance id.** The README says to "treat or revise it as
   `job_id`." The real instance key is **`worker_name`**. Joining on `inst_id` will silently
   fan out.
3. **`pai_sensor_table` and `pai_machine_metric` are LIFETIME AGGREGATES** — one row per
   instance, holding means. **There is no time series in the main trace.** This is why Tier A
   exists.
4. **CPU-only machines exist.** `pai_machine_spec` contains rows with `gpu_type='CPU'`,
   `cap_gpu=0`. Filter `cap_gpu > 0` before any GPU analysis.
5. **`gpu_wrk_util = 0.0` is common.** Confirmed in the head sample. Filter zeros before
   computing cohort medians or the median is poisoned.
6. **Timestamps are offset by a constant.** Time-of-day and day-of-week are preserved in
   UTC+8; dates are fake. Use relative time only. Never print a date.
7. **`batch_time_norm` is normalised 0–1000.** Ratios, CoV, and divergence % are valid.
   Absolute durations and anything derived from them are assumptions — flag `estimated=True`.
8. **Filter `task_name == 'worker'`** for cohort analysis. A parameter server and a worker are
   not comparable, and mixing them manufactures fake stragglers.
9. **Stream large files.** Never `pd.read_csv` a multi-GB file. Use DuckDB or pyarrow.
10. **Trace is from 2020** — V100 / T4 / P100 / MISC (K40m, K80, M60). Own this on stage.

---

## What the data does NOT contain

Do not build detectors for, or claim diagnosis of, any of these — **no column exists**:

GPU temperature · power draw · ECC errors · NVLink errors · PCIe replay counts ·
NCCL / collective latency · SM occupancy · per-timestep telemetry (main trace) ·
root-cause annotations · precise fault onset timestamps

The only failure signal is `status ∈ {Terminated, Failed, Running, Waiting}` — outcome, never
cause.

---

## Ground truth for the benchmark

**Tier A (primary):** the four documented jobs above, plus divergence events derived from
`coefficient_variation.csv` via changepoint detection. **Publish the derivation method.** These
are labels *derived from published qualitative ground truth* — describe them that way, never as
hand-annotated incidents.

**Tier B (secondary):** `status='Failed'` prediction from pre-failure aggregates. Real and at
scale, but no causal labels.

---

## Development dataset

Sample **by machine**, never by row — random row sampling destroys every join and every
co-location statistic. Full spec, invariants, and layout: `docs/DATA_ANALYSIS.md` §9.

---

## Licensing

`clusterdata` ships its own LICENSE. Trace data is **not** redistributed in this repo —
`data/` is gitignored. Cite the papers:

- Weng et al., *MLaaS in the Wild*, NSDI '22 — the main trace
- Xiao et al., *AntMan*, OSDI '20 — the mini-batch-time release
