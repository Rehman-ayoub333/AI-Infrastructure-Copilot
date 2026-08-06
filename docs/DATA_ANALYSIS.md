# Dataset analysis — Alibaba GPU Cluster Trace v2020

**Analyst note:** this is the B-02 go/no-go gate. Read §1 and §13 first if you read nothing else.

**Evidence basis:** all seven `.header` files, all three `README.md` files, the `mini-batch-time`
README, and head-samples of `pai_sensor_table.csv`, `pai_instance_table.csv`,
`pai_machine_spec.csv`, `job_1_norm.csv`, `coefficient_variation.csv`. Claims marked
**[UNVERIFIED]** require row-level computation that is currently blocked — see §14.

---

## 1. Verdict, up front

**The dataset is usable, but not in the way we designed for. The project survives; the fault
vocabulary does not.**

Three findings drive everything below.

### 1.1 I was wrong about the failure labels — correcting the record

In the strategy document I wrote that Alibaba Cluster Trace **V2** ships "~120 annotated real
failure cases," and made that the go/no-go gate.

That is a **different dataset**. Alibaba publishes several traces under `clusterdata`. The one
with annotated microservice failure cases is the *microservices* V2 trace. What you have here
is `cluster-trace-gpu-v2020` — the GPU/PAI trace behind the NSDI '22 paper *MLaaS in the Wild*.

**This trace contains no annotated failure cases and no root-cause labels.** It has a `status`
column (`Running` / `Terminated` / `Failed` / `Waiting`), which tells you *that* something
failed, never *why*. My earlier claim did not survive contact with the data, and the plan has
to change accordingly.

### 1.2 The main trace has no time-series telemetry

This is the finding that matters most architecturally.

`pai_sensor_table` and `pai_machine_metric` are **lifetime aggregates — one row per instance,
holding the mean over that instance's entire life.** From the trace README, verbatim:

> *"all the sensor metrics (CPU, GPU, Memory, I/O) in this table are collected for each
> instance (indexed by `worker_name`) but not task, taking the average of all data in the
> instance's lifetime"*

> *"these metrics are machine-level metrics, taking average of the sensor data during the
> instance's lifetime"*

There is no `(timestamp, device, metric, value)` stream anywhere in the main trace. Our
`TelemetrySample` model, the replay clock, and windowed cross-rank detection all assume one
exists. **On the main trace, they cannot work as designed.**

### 1.3 `mini-batch-time/` is exactly what we needed, and it was easy to miss

Buried in a subdirectory is a second, much smaller dataset that is a near-perfect fit:

`job_1_norm.csv` — confirmed columns `,worker,gpu,time,batch_time_norm`:

```
,worker,gpu,time,batch_time_norm
0,0,25,1,476
1,1,25,1,468
2,2,25,1,509
```

That is **per-worker, per-iteration processing time** — 10 workers per job, long format.
`time` is the iteration index; `batch_time_norm` is the mini-batch duration normalised to
0–1000. It is `iteration_time_ms` in all but name, and it is real production data from
Alibaba PAI, published alongside the AntMan (OSDI '20) paper.

And the README **documents the ground truth in prose**:

| File | Documented behaviour |
|---|---|
| `job_1_norm.csv` | *"Straggler (worker 6) emerges in the middle of the training."* ← labelled straggler **and** approximate onset |
| `job_2_norm.csv` | *"variation seems stable… different workers have different mini-batch times"* ← **the healthy control** |
| `job_3_norm.csv` | *"There could be multiple stragglers."* |
| `job_4_norm.csv` | *"multiple stragglers. The mini-batch time may fluctuate."* |
| `coefficient_variation.csv` | **100 jobs × 10 workers**, per-iteration coefficient of variation |

Confirmed shape of `coefficient_variation.csv`: wide format, row per job (`job_00`…`job_99`),
columns `0…1999` (iteration index), right-padded with empty cells because jobs have different
lengths. Sampled: `job_00` ≈ 370 iterations, `job_01` ≈ 1000+.

**This is the detection substrate.** It is small, real, cohort-structured, and comes with
published straggler ground truth.

---

## 2. What each dataset contains

### 2.1 Directory inventory

```
clusterdata/
├── cluster-trace-gpu-v2020/          ← PRIMARY
│   ├── data/                         7 CSVs + 7 .header files
│   ├── mini-batch-time/data/         5 CSVs  ← THE DETECTION SUBSTRATE
│   ├── analysis/                     analysis.ipynb, utils.py, philly_runtime.csv
│   ├── simulator/                    scheduler simulator + 2 derived job traces
│   └── figures/                      9 PNGs
└── cluster-trace-gpu-v2023/          ← SECONDARY (openb pod/node lists)
```

### 2.2 Main trace — entity model

The trace models a three-level hierarchy, stated explicitly in the README:

```
Job  ──*  Task  ──*  Instance          (one job → many tasks → many instances)
                          │
                          └── runs on one Machine
```

- **Job** — a user submission
- **Task** — a role within the job (`ps`, `worker`, `evaluator`)
- **Instance** — one container/process of a task. **An instance is a rank.** A task with
  `inst_num = 10` is a 10-way cohort.

### 2.3 Table-by-table

| Table | Grain | tar.gz | Role for us |
|---|---|---|---|
| `pai_job_table` | 1 row / job | 60M | Job lifecycle + status |
| `pai_task_table` | 1 row / task | 34M | **Cohort size (`inst_num`)**, resource request, `gpu_type` |
| `pai_instance_table` | 1 row / instance | 663M | **Instance → machine mapping.** The attribution backbone. |
| `pai_sensor_table` | 1 row / instance | 388M | Per-instance resource **aggregates** |
| `pai_machine_metric` | 1 row / instance | 198M | Machine-level **aggregates** during that instance |
| `pai_machine_spec` | 1 row / machine | 32K | Machine capacity + GPU type |
| `pai_group_tag_table` | 1 row / instance | 53M | Workload semantics (`bert`, `ctr`, `nmt`…) |

Uncompressed total is **[UNVERIFIED]**, estimated **6–10 GB**.

---

## 3. Every column

### `pai_job_table` — `job_name, inst_id, user, status, start_time, end_time`

| Column | Meaning | Notes for us |
|---|---|---|
| `job_name` | Desensitised job id | **PK.** Joins to task + instance |
| `inst_id` | Effectively `job_id` (1:1 with `job_name`) | Joins to sensor + group_tag. Confusingly named. |
| `user` | Desensitised user | Multi-tenancy signal |
| `status` | `Running` / `Terminated` / `Failed` / `Waiting` | **Only `Terminated` = success.** Our only failure label. |
| `start_time` | Submission, seconds | Offset by a constant for desensitisation |
| `end_time` | Completion, seconds | `end − start` = wall duration |

**Time semantics (from README):** seconds, offset by a constant. Time-of-day and day-of-week
are preserved in UTC+8; dates are fake. **Consequence: intra-day and weekly seasonality are
real and analysable; absolute dates are meaningless.**

### `pai_task_table` — `job_name, task_name, inst_num, status, start_time, end_time, plan_cpu, plan_mem, plan_gpu, gpu_type`

| Column | Meaning | Notes for us |
|---|---|---|
| `task_name` | Role: `ps`, `worker`, `evaluator`, `tensorflow` | **Filter to `worker` for cohort analysis** — a PS and a worker are not comparable |
| `inst_num` | Instances launched | **Cohort size. `inst_num ≥ 4` is our detector's minimum.** |
| `plan_cpu` | CPU % requested (600 = 6 cores) | |
| `plan_mem` | GB requested | |
| `plan_gpu` | GPU % requested (50 = half a GPU) | **`plan_gpu < 100` ⇒ GPU sharing ⇒ contention risk.** Key causal signal. |
| `gpu_type` | `V100`, `T4`, `P100`, `MISC`… | **`MISC` = older gen (K40m/K80/M60). Heterogeneity signal.** |

`task.start_time − job.start_time` = **scheduling latency** (README states this explicitly).

### `pai_instance_table` — `job_name, task_name, inst_name, worker_name, inst_id, status, start_time, end_time, machine`

| Column | Meaning | Notes for us |
|---|---|---|
| `worker_name` | Unique instance id | **The join key to sensor + machine_metric.** Use this, not `inst_name`. |
| `machine` | Host | **The attribution key.** Instance → machine → other instances on that machine. |
| `status` | Per-instance outcome | Instance-level failure label |
| `start_time` / `end_time` | Instance lifetime | **`end − start` per instance within a task = the straggler proxy on the main trace** |

**This table is the backbone.** It is the only place instances, tasks, and machines meet.

### `pai_sensor_table` — 16 columns

`job_name, task_name, worker_name, inst_id, machine, gpu_name, cpu_usage, gpu_wrk_util, avg_mem, max_mem, avg_gpu_wrk_mem, max_gpu_wrk_mem, read, write, read_count, write_count`

| Column | Meaning | Notes for us |
|---|---|---|
| `gpu_name` | Device on host, e.g. `/dev/nvidia5` | **Device-level attribution.** Lets us blame a specific GPU. |
| `cpu_usage` | CPU % **used** | Compare against `plan_cpu` → over/under-provisioning |
| `gpu_wrk_util` | GPU % **used** | **Primary efficiency metric.** Compare against `plan_gpu`. |
| `avg_mem` / `max_mem` | Host RAM GB | |
| `avg_gpu_wrk_mem` / `max_gpu_wrk_mem` | GPU RAM GB | |
| `read` / `write` | Network bytes in/out | **Closest thing to a network signal.** Not per-link, not latency. |
| `read_count` / `write_count` | Network op counts | |

**All values are lifetime means.** In the head sample, three workers of job
`c6acdbd813439f3ca63a9406` all show `gpu_wrk_util = 0.0` with non-zero CPU — a CPU-only or
stalled workload. Worth noting: `gpu_wrk_util = 0` is common and must be filtered before any
GPU-efficiency statistics, or it will poison the cohort median.

### `pai_machine_metric` — 12 columns

`worker_name, machine, start_time, end_time, machine_cpu_iowait, machine_cpu_kernel, machine_cpu_usr, machine_gpu, machine_load_1, machine_net_receive, machine_num_worker, machine_cpu`

| Column | Meaning | Notes for us |
|---|---|---|
| `machine_num_worker` | **Co-located instance count** | **The single most valuable causal column in the trace.** High co-location + slow instance = interference, not hardware fault. |
| `machine_cpu_iowait` | I/O wait | I/O starvation signal |
| `machine_load_1` | 1-min load average | Machine pressure |
| `machine_gpu` | Machine-wide GPU util | Contrast against the instance's own `gpu_wrk_util` |
| `machine_net_receive` | Machine network in | |

**This table is what makes root-cause analysis possible at all.** Without
`machine_num_worker`, a slow instance is unexplainable; with it, the agent can distinguish
"this machine is oversubscribed" from "this instance is anomalous."

### `pai_machine_spec` — `machine, gpu_type, cap_cpu, cap_mem, cap_gpu`

Confirmed sample: `7399a758eb02bae1a3621236,CPU,96,512,0` — note `gpu_type = CPU`,
`cap_gpu = 0`. **The trace includes CPU-only machines.** These must be excluded from GPU
analysis. 32K compressed ⇒ a few thousand rows. Load this whole, always.

### `pai_group_tag_table` — `inst_id, user, gpu_type_spec, group, workload`

| Column | Notes for us |
|---|---|
| `group` | Repeated-instance tag — **instances sharing a `group` have similar inputs, so they're comparable across jobs.** A second, cross-job cohort definition. |
| `workload` | `bert`, `ctr`, `graphlearn`, `nmt`… **only ~9% coverage** (README). Useful for demo colour, not for statistics. |
| `gpu_type_spec` | Empty if no GPU-type requirement |

### `mini-batch-time/job_N_norm.csv` — `index, worker, gpu, time, batch_time_norm`

| Column | Meaning |
|---|---|
| `worker` | Worker id 0–9. **The rank.** |
| `gpu` | GPU % allocated (25, 20, 50 depending on job) |
| `time` | **Iteration index** — the time axis |
| `batch_time_norm` | Mini-batch duration, normalised 0–1000. **This is `iteration_time`.** |

### `mini-batch-time/coefficient_variation.csv`

Wide: row = job (`job_00`…`job_99`), columns `0…1999` = iteration index, value = CoV (σ/µ)
across that job's 10 workers at that iteration. Right-padded with empties.

**CoV *is* a straggler metric.** A rising CoV means workers are diverging. 100 jobs of it is
a population-scale labelled-ish signal.

---

## 4. Relationships

```
                   pai_machine_spec
                   (machine, gpu_type, cap_*)
                            │ machine
                            ▼
 pai_job_table ──job_name──▶ pai_task_table ──job_name+task_name──▶ pai_instance_table
   (status,                   (inst_num,                              (worker_name, machine,
    start/end)                 plan_gpu,                               status, start/end)
        │                      gpu_type)                                    │
        │ inst_id                                                           │ worker_name
        ▼                                                                   ├──────────────┐
 pai_group_tag_table                                                        ▼              ▼
   (group, workload)                                            pai_sensor_table   pai_machine_metric
                                                                (gpu_wrk_util,     (machine_num_worker,
                                                                 gpu_name, r/w)     iowait, load_1)

 ─────────────────────────────────────────────────────────────────────────────────────────
 mini-batch-time/  (NO JOIN KEY to the above — a separate, independent release)
   job_N_norm.csv           worker × iteration × batch_time_norm
   coefficient_variation.csv  100 jobs × iteration × CoV
```

### Join keys

| From | To | Key | Cardinality |
|---|---|---|---|
| job | task | `job_name` | 1:N |
| task | instance | `job_name` + `task_name` | 1:N |
| instance | sensor | `worker_name` | 1:1 |
| instance | machine_metric | `worker_name` | 1:1 |
| instance | machine_spec | `machine` | N:1 |
| job | group_tag | `inst_id` | 1:1 |

**Critical limitation: `mini-batch-time` shares no key with the main trace.** They are separate
releases from the same cluster. We cannot say "this straggler ran on that machine." Any
narrative connecting them is an inference, and must be labelled as one on stage.

**Naming trap:** `inst_id` is *not* an instance id. The README says to "treat or revise it as
`job_id`." `worker_name` is the real instance identifier. Getting this backwards will silently
produce wrong joins.

---

## 5. Are there usable failure events, anomalies, and timestamps?

Graded honestly.

| Need | Available? | Evidence | Grade |
|---|---|---|---|
| Per-iteration time series per rank | **Yes**, in `mini-batch-time` only | `job_N_norm.csv` confirmed | **A** |
| Labelled stragglers | **Yes**, prose-documented | README: "Straggler (worker 6)…" | **B+** — real but qualitative |
| A healthy control | **Yes** | `job_2_norm.csv` | **A** |
| Population straggler signal | **Yes**, 100 jobs | `coefficient_variation.csv` | **A−** |
| Job/task/instance failures | **Yes** | `status = 'Failed'` | **B** — outcome, no cause |
| Failure timestamps | **Yes** | `start_time` / `end_time` | **B** — end time, not onset |
| Machine attribution | **Yes** | `instance.machine` | **A** |
| Device attribution | **Yes** | `sensor.gpu_name` | **A−** |
| Co-location / interference | **Yes** | `machine_num_worker`, `load_1`, `iowait` | **A** |
| Resource over-provisioning | **Yes** | `plan_*` vs `*_usage` | **A** |
| **Root-cause labels** | **No** | — | **F** |
| **GPU temperature** | **No** | — | **F** |
| **ECC / NVLink / PCIe errors** | **No** | — | **F** |
| **NCCL / collective latency** | **No** | — | **F** |
| **Per-timestep telemetry (main trace)** | **No** | Aggregates only | **F** |
| **Precise straggler onset** | **No** | "middle of training" | **D** — derivable, not given |

### What this kills

Four of our eight fault classes have **zero** supporting data:

| Fault class | Verdict |
|---|---|
| `THERMAL_THROTTLE` | **Delete.** No temperature column exists. |
| `ECC_STORM` | **Delete.** No ECC column exists. |
| `NVLINK_FAULT` | **Delete.** No NVLink column exists. |
| `NIC_DEGRADATION` | **Demote.** Only lifetime `read`/`write` byte totals — no latency, no per-link data. Cannot be honestly claimed. |

Keeping these and evaluating them only on synthetic data, while implying real-data validation,
is exactly the overclaim that gets caught in Q&A by someone who knows this trace. Several
people at an AI Infra Summit will know this trace — it is the NSDI '22 dataset.

### What this enables — the replacement vocabulary

Every class below is directly supported by named columns:

| New fault class | Evidence columns |
|---|---|
| `SILENT_STRAGGLER` | `batch_time_norm` divergence; instance duration spread |
| `COLOCATION_INTERFERENCE` | `machine_num_worker`, `machine_load_1`, `machine_cpu` |
| `GPU_SHARE_CONTENTION` | `plan_gpu < 100` + peers on same `gpu_name` |
| `IO_STARVATION` | `machine_cpu_iowait`, `read_count`/`write_count` |
| `RESOURCE_MISMATCH` | `plan_gpu` vs `gpu_wrk_util`, `plan_mem` vs `max_mem` |
| `HARDWARE_HETEROGENEITY` | `gpu_type` = `MISC` vs `V100` on comparable tasks |
| `JOB_FAILURE` | `status = 'Failed'` |

**This is not a downgrade.** Co-location interference and GPU-share contention are *the*
central problems of shared GPU clusters — they are the subject of the NSDI '22 paper this
trace accompanies. We can cite that paper as evidence the problem is real and expensive.

---

## 6. Minimum viable subset for the MVP

**Drop `pai_instance_table` from the MVP if disk or time is tight** — it is the largest file
(663 MB compressed) and its only irreplaceable column is `machine`.

### Tier A — detection (tiny, load whole, do this first)

| File | Columns | Est. size |
|---|---|---|
| `mini-batch-time/job_1_norm.csv` | all 5 | < 1 MB |
| `mini-batch-time/job_2_norm.csv` | all 5 | < 1 MB |
| `mini-batch-time/job_3_norm.csv` | all 5 | < 1 MB |
| `mini-batch-time/job_4_norm.csv` | all 5 | < 1 MB |
| `mini-batch-time/coefficient_variation.csv` | all | ~ 3 MB |

**Everything the straggler detector needs is here, and it is under 10 MB.** You can build and
validate FT-05 on day one without touching a gigabyte.

### Tier B — attribution & scale

| File | Columns needed | Drop |
|---|---|---|
| `pai_machine_spec` | all 5 | — (32K, load whole) |
| `pai_task_table` | `job_name, task_name, inst_num, status, start_time, end_time, plan_gpu, gpu_type` | `plan_cpu`, `plan_mem` |
| `pai_instance_table` | `job_name, task_name, worker_name, status, start_time, end_time, machine` | `inst_name`, `inst_id` |
| `pai_sensor_table` | `worker_name, machine, gpu_name, gpu_wrk_util, cpu_usage, max_gpu_wrk_mem, read, write` | `avg_mem`, `max_mem`, `avg_gpu_wrk_mem`, `read_count`, `write_count`, `job_name`, `task_name`, `inst_id` |
| `pai_machine_metric` | `worker_name, machine, start_time, end_time, machine_num_worker, machine_cpu_iowait, machine_load_1, machine_gpu` | `machine_cpu_kernel`, `machine_cpu_usr`, `machine_net_receive`, `machine_cpu` |

### Excluded from MVP

- `pai_job_table` — job-level status is derivable from tasks; add later if needed
- `pai_group_tag_table` — 9% workload coverage; nice demo colour, no statistical value
- `simulator/`, `analysis/`, `cluster-trace-gpu-v2023/` — not needed
- `philly_runtime.csv` — comparison data from the paper, not ours

---

## 7. Data flow

```
┌─ TIER A ────────────────────────────────────────────────────────────────────┐
│ job_N_norm.csv                                                              │
│   (worker, time, batch_time_norm)                                           │
│        │  melt → TelemetrySample(ts=time, rank=worker,                      │
│        │                          metric=ITERATION_TIME_NORM, value=…)      │
│        ▼                                                                    │
│   REPLAY ENGINE ── virtual clock, iteration index AS the time axis ──▶ DuckDB│
│        │                                                                    │
│        ▼                                                                    │
│   STRAGGLER DETECTOR  (median/MAD across the 10 workers per iteration)       │
│        │                                                                    │
│        └──▶ Anomaly(rank=6, divergence_pct=…, onset_ts=…)                    │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │
┌─ TIER B ──────────────────────────────▼─────────────────────────────────────┐
│ instance ⋈ sensor ⋈ machine_metric ⋈ machine_spec   (by worker_name/machine)│
│        │                                                                     │
│        ▼                                                                     │
│   ATTRIBUTION CONTEXT — for the suspect instance:                            │
│     • machine_num_worker      → is the host oversubscribed?                  │
│     • peers on same gpu_name  → GPU sharing contention?                      │
│     • machine_cpu_iowait      → I/O starvation?                              │
│     • plan_gpu vs gpu_wrk_util→ under-utilising its own request?             │
│     • gpu_type (MISC vs V100) → slower hardware?                             │
│     • sibling instance durations → cohort spread                             │
│        │                                                                     │
│        ▼                                                                     │
│   DIAGNOSIS AGENT — tools query the above, hypothesise, test, conclude        │
│        │                                                                     │
│        ├──▶ Diagnosis(fault_class, culprit_machine, confidence, evidence)    │
│        ├──▶ CostImpact  (cohort size × duration × GPU-hour price × degradation)│
│        └──▶ Runbook     (avoid machine / raise plan_gpu / pin gpu_type)       │
│                                     │                                        │
│                                     ▼                                        │
│   BENCHMARK  ── vs threshold baseline, scored on:                            │
│      Tier A: documented stragglers (job 1/3/4) + healthy control (job 2)     │
│      Tier B: status='Failed' + derived interference labels                   │
└──────────────────────────────────────────────────────────────────────────────┘
```

### The honest framing of the time axis

In Tier A, **iteration index is the time axis, not wall-clock.** Replaying at "60×" means 60
iterations per second. This is legitimate — training progress is genuinely measured in
iterations — but say it plainly rather than implying seconds.

---

## 8. Dependency map

```
 LOAD ORDER (top has no dependencies)

 1. pai_machine_spec ─────────────┐  (32K, load whole, no deps)
 2. mini-batch-time/*.csv ────────┤  (independent island, no deps)
                                  │
 3. pai_task_table ───────────────┤  needs: nothing (job_name is self-contained)
                                  │
 4. pai_instance_table ───────────┤  needs: task (job_name+task_name), spec (machine)
                                  │
 5. pai_sensor_table ─────────────┤  needs: instance (worker_name)
 6. pai_machine_metric ───────────┘  needs: instance (worker_name)

 7. pai_job_table          optional, needs nothing
 8. pai_group_tag_table    optional, needs job (inst_id)
```

**Build implication:** items 1–2 have no dependencies and cover the entire detection path.
Start there. A working straggler detector on `mini-batch-time` is Milestone A, and it is
reachable in hours, not days.

---

## 9. Development dataset specification

**Target: 150–250 MB, preserving joins and distributions.** Cannot be generated right now —
see §14 — so here is the exact spec to run once unblocked.

### Sampling strategy — sample by machine, not by row

Random row sampling destroys every join and every co-location statistic. Instead:

1. From `pai_machine_spec`, select **all machines with `cap_gpu > 0`** (drops CPU-only hosts),
   then take a **stratified sample by `gpu_type`** preserving the original type mix — target
   ~200 machines.
2. From `pai_instance_table`, keep **all instances whose `machine` is in that set**. This
   preserves co-location structure exactly: if a machine is in, all its tenants are in.
3. From `pai_task_table`, keep tasks having ≥1 surviving instance.
4. From `pai_sensor_table` and `pai_machine_metric`, keep rows whose `worker_name` survives.
5. Copy `mini-batch-time/` **whole** — it is under 10 MB and is the detection substrate.
6. Write **Parquet + zstd**, not CSV. Expect 5–10× shrink and far faster loads.

### Must-preserve invariants — assert these after generation

- [ ] `gpu_type` distribution within 2 pp of the full trace
- [ ] `inst_num` distribution preserved (do **not** truncate multi-instance tasks — cohorts are the product)
- [ ] `status` class balance (`Terminated` / `Failed` / `Running` / `Waiting`) within 1 pp
- [ ] `machine_num_worker` distribution preserved
- [ ] **Zero orphan `worker_name`s** across instance ⋈ sensor ⋈ machine_metric
- [ ] `gpu_wrk_util` distribution (excluding zeros) within 2 pp by decile
- [ ] ≥ 500 tasks with `inst_num ≥ 4` survive — **without these there is no cohort to analyse**

### Layout

```
data/dev/
├── machine_spec.parquet
├── task.parquet
├── instance.parquet
├── sensor.parquet
├── machine_metric.parquet
├── minibatch/            (copied whole)
└── MANIFEST.json         row counts, checksums, sampling seed, invariant results
```

`MANIFEST.json` matters: it is what lets you state on stage exactly how the dev set was
derived. Never demo from a subset you cannot describe.

---

## 10. Per-component recommendations

### Replay engine

- **Source:** `mini-batch-time/job_N_norm.csv`
- **Columns:** `worker`, `time`, `batch_time_norm`
- **Preprocess:** melt to `TelemetrySample(ts=time, rank=worker, metric=ITERATION_TIME_NORM,
  value=batch_time_norm, job_id=job_N)`. Sort by `time`. Assert `time` monotonic per worker.
- **Time axis:** iteration index. Label it as such everywhere.
- **Secondary:** `coefficient_variation.csv` → melt wide→long, drop padded empties, giving 100
  jobs of population signal.

### Anomaly detection

- **Primary:** median/MAD across the 10 workers **within each iteration** — cross-sectional,
  which is exactly what our `StragglerDetector` already specifies. No design change needed.
- **Threshold:** `straggler_min_divergence_pct` must be **recalibrated** against the real
  spread. `job_2` is documented as having *"different workers with different mini-batch
  times"* even when healthy — so baseline variance is non-trivial. **[UNVERIFIED — compute
  `job_2`'s per-iteration CoV distribution and set the floor above its 95th percentile.]**
- **Secondary (Tier B):** per-task instance-duration spread. Same statistic, coarser data.
- **Delete:** `ThermalDetector`, and `CollectiveDetector` as specified. Replace with
  `InterferenceDetector` (`machine_num_worker` + `machine_load_1`) and `UtilizationDetector`
  (`plan_gpu` vs `gpu_wrk_util`).

### Root-cause analysis

Rewrite the agent's tools against real columns:

| Tool | Backing data |
|---|---|
| `compare_workers` | `batch_time_norm` across the cohort at an iteration range |
| `get_machine_context` | `machine_num_worker`, `machine_load_1`, `machine_cpu_iowait`, `machine_gpu` |
| `get_colocated_instances` | all instances sharing `machine` with overlapping lifetimes |
| `get_gpu_sharing` | instances sharing `machine` + `gpu_name` |
| `get_resource_plan_vs_actual` | `plan_gpu`/`plan_cpu`/`plan_mem` vs `gpu_wrk_util`/`cpu_usage`/`max_mem` |
| `get_machine_spec` | `gpu_type`, `cap_gpu` — is this a `MISC` box? |

**This tool set is stronger than the original.** Every one returns real measured data, and
together they let the agent genuinely distinguish interference from contention from bad
hardware generation — a distinction that matters operationally and that no threshold alert
can make.

### Cost estimation

- **Degradation:** `(suspect_batch_time − cohort_median) / cohort_median`, measured.
- **Blast radius:** cohort size from `inst_num`, so the synchronous-collective argument holds.
- **Duration:** `end_time − start_time` from the instance table.
- **Waste:** `plan_gpu` requested vs `gpu_wrk_util` used → *"this job reserved 4 GPUs and used
  1.2"* is computable, real, and immediately legible to an infrastructure audience.
- **Price:** ~~still a placeholder (B-07)~~ **RESOLVED AT T-27 BY REMOVING IT.** No price was
  ever cited, so the meter now reads in **GPU-hours** and dollars are an optional overlay that
  requires a price *and* its source (`config.py` refuses one without the other). This is
  strictly better than citing a US-cloud list price for Alibaba PAI hardware, which would have
  been an assumption dressed as a citation. An infrastructure audience can apply its own price;
  GPU-hours are the number we can actually defend.
- **[UNVERIFIED]** — total reclaimable GPU-hours across the trace. This is the single most
  quotable number available to us. **Compute it.**

### Benchmark & evaluation

**Tier A — primary, defensible:**

| Case | Ground truth | Source |
|---|---|---|
| `job_1` | Straggler = worker 6, onset mid-training | README prose |
| `job_2` | **No straggler** — false-positive control | README prose |
| `job_3` | Multiple stragglers | README prose |
| `job_4` | Multiple stragglers, fluctuating | README prose |
| 100 jobs | CoV-derived divergence events | `coefficient_variation.csv` |

**Method:** derive precise onset from CoV changepoint, publish the derivation, and state
plainly that labels are *derived from published qualitative ground truth*. That is honest and
defensible. Claiming hand-annotated incident labels is not.

**Tier B — secondary:** predict `status='Failed'` from pre-failure aggregates. Weaker (no
causal labels) but it is real, at scale, and adds a second axis.

**Baseline:** static threshold on absolute `batch_time_norm`. It will miss `job_1`'s worker 6
if the divergence stays inside the band — **[UNVERIFIED, and this is the load-bearing
assumption of the whole pitch. Verify it before anything else.]**

---

## 11. Risks, gaps, assumptions

| # | Risk | Severity | Mitigation |
|---|---|---|---|
| R1 | Main trace has no time-series telemetry | **Critical** | Two-tier architecture (§7). Tier A carries detection. |
| R2 | No root-cause labels anywhere | **Critical** | Evaluate detection + attribution, not cause classification. Say so. |
| R3 | `mini-batch-time` doesn't join to main trace | **High** | Keep tiers separate in the narrative. Never imply a join. |
| R4 | Only 4 detailed straggler jobs | **High** | Augment with 100 CoV jobs; keep synthetic scenarios for breadth |
| R5 | Straggler onset is qualitative | **High** | Derive via changepoint, publish the method, own the derivation |
| R6 | Batch times are normalised 0–1000 | Medium | Ratios and CoV are unaffected. Cost needs a stated assumption. |
| R7 | `gpu_wrk_util = 0` rows are common | Medium | Filter before cohort statistics or the median is poisoned |
| R8 | CPU-only machines in `machine_spec` | Medium | Filter `cap_gpu > 0` |
| R9 | Timestamps offset by a constant | Low | Relative time is all we use. Do not print fake dates. |
| R10 | Trace is from 2020 (V100/T4/MISC) | Medium | **Own it:** the *method* is hardware-agnostic; this is the best public data available |
| R11 | CSVs have **no header row** (main trace) | Medium | `header=None, names=<from .header>`. `mini-batch-time` **does** have headers — inconsistent, easy to get wrong |
| R12 | `inst_id` is a job id, not an instance id | Medium | Follow `GLOSSARY.md`; join on `worker_name` |
| R13 | Uncompressed size 6–10 GB | Medium | Dev subset (§9) + Parquet |
| R14 | Judges may know this trace | **High** | **Be precise about what it does and doesn't contain. Precision here is a credibility asset.** |

---

## 12. Impact on the existing spec

| Artifact | Change |
|---|---|
| `models.py::Metric` | Delete `GPU_TEMP_C`, `ECC_ERR_COUNT`, `NVLINK_ERR_COUNT`, `PCIE_REPLAY_COUNT`, `COLLECTIVE_LATENCY_MS`, `SM_OCCUPANCY_PCT`. Add `ITERATION_TIME_NORM`, `COLOCATED_WORKERS`, `MACHINE_LOAD_1`, `CPU_IOWAIT`, `PLAN_GPU_PCT`, `GPU_UTIL_PCT`. |
| `models.py::FaultClass` | Delete `THERMAL_THROTTLE`, `ECC_STORM`, `NVLINK_FAULT`. Add `COLOCATION_INTERFERENCE`, `GPU_SHARE_CONTENTION`, `RESOURCE_MISMATCH`, `HARDWARE_HETEROGENEITY`. Demote `NIC_DEGRADATION`. |
| `detect/thermal.py` | **Delete.** No supporting data. |
| `detect/collective.py` | **Rewrite** as `detect/interference.py`. |
| `agent/tools.py` | Replace all five tools with the six in §10. |
| `replay/adapters/alibaba.py` | Split into `minibatch.py` (Tier A) and `pai.py` (Tier B). |
| `replay/adapters/philly.py` | **Delete.** Unnecessary — we have a working primary source. |
| `FEATURES.md` FT-06, FT-07 | Rewrite against new detectors. |
| `DATA_SOURCES.md` | Rewrite entirely — currently describes the wrong dataset. |
| `DEMO_SCRIPT.md` | Replace the NIC-degradation narrative with a contention narrative. |

---

## 13. Should we still build this?

**Yes — refine, don't pivot.** The thesis holds; the fault vocabulary must change.

### What survives, and is now better evidenced

The core claim was: *silent degradation costs real money, threshold alerting cannot see it,
and an agent that correlates telemetry can name the culprit.* This dataset **supports that
claim with real production data** — Alibaba's own README documents stragglers emerging
mid-training in real jobs, and the NSDI '22 paper accompanying the trace is about precisely
this problem.

We also gain something we did not have: **`machine_num_worker` makes genuine root-cause
attribution possible.** Distinguishing "your job is slow because the box is oversubscribed"
from "your job is slow because it's on a K80" is a real, valuable, defensible diagnosis. That
is a stronger demo than a synthetic NIC fault, because it is measured.

### What must change, and why refusing to change is dangerous

We cannot claim thermal, ECC, or NVLink diagnosis. The data does not contain those columns.
**This trace is well known — it is the NSDI '22 dataset, and an AI Infra Summit audience is
exactly the population most likely to contain someone who has used it.** Being caught
overclaiming would cost more than the feature was ever worth.

### The refined pitch

> *"GPU clusters are shared. Alibaba's own production trace shows workers in the same training
> job diverging mid-run — one worker falls behind, and because training is synchronous, the
> whole job pays. Nothing crosses a threshold. We detect the divergence, attribute it to the
> specific machine and the specific co-tenant causing it, and price the waste."*

Same shape, fully evidenced, and it lands harder because every number is measured.

### Honest counter-argument

The 2020 hardware (V100/T4/MISC) is dated for a 2026 audience, and normalised batch times mean
the cost model rests on a stated assumption rather than a measured duration. Both are
survivable if declared. The alternative — synthetic-only — is weaker, because "we made up the
data" is a worse answer than "the data is from 2020."

**Recommendation: proceed, with the §12 changes applied before any code is written.**

---

## 14. Blocked — and what unblocks it

**The Linux sandbox will not start: *"Not enough disk space to set up the workspace."*** That
is disk pressure on your machine, and it blocks everything requiring computation.

### Blocked right now

- Exact row counts and uncompressed sizes for all seven tables
- `status` class distribution — **how many `Failed` records actually exist**
- Distribution of `inst_num` — **how many real cohorts of ≥4 exist**
- `job_2` baseline CoV → the detector's false-positive floor
- Whether the `job_1` worker-6 straggler stays under a static threshold (**the load-bearing assumption**)
- `gpu_type` mix, `machine_num_worker` distribution, `gpu_wrk_util` deciles
- Total reclaimable GPU-hours — our most quotable number
- Generating the dev dataset (§9)

### To unblock

Free disk space and re-run. **Rough estimate: 15–20 GB free** — raw trace 6–10 GB, Parquet
dev set 0.5 GB, plus sandbox overhead. Once the shell is back, the analysis in §14 is roughly
30 minutes of compute.

### Priority order once unblocked

1. **Does `job_1`'s straggler evade a static threshold?** If no, the entire pitch needs
   rethinking. Ten minutes of work; highest information content in the project.
2. `job_2` baseline CoV → calibrate the detector floor
3. `status='Failed'` counts and `inst_num ≥ 4` counts → confirm Tier B is worth building
4. Generate the dev dataset
5. Everything else

**Until item 1 is answered, do not write detector code.**
