# System design

**Status:** implementation-ready pending Phase 0 re-validation (`VALIDATION_REPORT.md` §6).
**Owns:** system boundaries, the dual-substrate decision, deployment, end-to-end sequence.
**Does not own:** module internals (`MODULE_SPECIFICATIONS.md`), agent internals
(`AI_AGENT_DESIGN.md`).

---

## 1. The architectural problem this design solves

Earlier design assumed one telemetry substrate. The data does not provide one.

| | `mini-batch-time` (Tier A) | PAI main trace (Tier B) |
|---|---|---|
| Granularity | per-worker, per-10s | per-instance lifetime aggregate |
| Time series? | **Yes** | **No** |
| Cohort? | 10 workers/job, 4 jobs | tasks with `inst_num ≥ 4`, thousands |
| Machine attribution? | **No `machine` column** | **Yes** — `instance.machine` |
| Co-location context? | No | **Yes** — `machine_num_worker` |
| Real durations? | seconds, but values normalised | **Yes** — real `start/end_time` |
| Join key between them? | **NONE** | **NONE** |

**The trap:** detect on A, explain with B, and the explanation is unfounded. *"How do you know
worker 0's slowdown was co-location?"* → *"We don't."* That kills the root-cause claim.

## 2. The resolution — dual substrate, one algorithm

**Run the same detection algorithm on both substrates, for different and honest purposes.**

```
                    ┌──────────────────────────────────────────────┐
                    │   ONE ALGORITHM                              │
                    │   cohort median/MAD → delta-from-own-baseline│
                    │   → persistence scoring                      │
                    └───────────────┬──────────────────────────────┘
             ┌──────────────────────┴──────────────────────┐
             ▼                                             ▼
   ── SUBSTRATE A ──────────────────         ── SUBSTRATE B ──────────────────
   mini-batch-time, 4 jobs                    PAI trace, ~6,500 GPUs
   signal: batch_time_norm / 10s              signal: instance duration spread
                                                       within a task cohort
   PROVES: the method works live,             PROVES: the method scales, and
     with measurable time-to-detect             attribution is REAL — the
     against derived ground truth               straggler instance's machine
                                                joins to co-location, I/O,
   Live streaming. The demo.                    GPU sharing, hardware gen.
   NO attribution (no machine column).
                                              Batch analysis. The scale slide.
                                              NO time-to-detect (no time series).
```

**Why this is strictly better than the previous design**

1. **Attribution becomes real.** On Substrate B the chain
   `task → outlier instance → machine → machine_metric/sensor` is a genuine join. The agent's
   root-cause claim is founded.
2. **Nothing is fabricated.** Each substrate is used only for what it can support. We never
   assert a link across them.
3. **Both halves are defensible under questioning**, which is the actual bar at this event.
4. **The cost model moves to Substrate B**, where durations and GPU counts are real. Substrate A
   values are normalised 0–1000 and cannot yield absolute GPU-hours.

**The line we say on stage:** *"Substrate A proves the detector works in real time on
per-second data. Substrate B proves it works at 6,500-GPU scale and that we can name the
machine. We do not pretend they are the same job."*

## 3. Context diagram

```
   ┌────────────┐        ┌─────────────────────────────────────────┐
   │  Operator  │◀──ws──▶│         Infra Copilot                   │
   │ (browser)  │        │                                         │
   └────────────┘        │  replay ▸ detect ▸ agent ▸ cost ▸ fix   │
                         └──────┬───────────────────────┬──────────┘
                                │                       │
                       ┌────────▼────────┐     ┌────────▼─────────┐
                       │ Local dataset   │     │ Anthropic API    │
                       │ (read-only)     │     │ (OPTIONAL —      │
                       │ clusterdata/    │     │  fallback exists)│
                       └─────────────────┘     └──────────────────┘
```

**Trust boundaries.** Dataset is read-only and local. The Anthropic API is the *only* network
dependency and must degrade gracefully. No inbound network. No user data. No auth (single
operator, local).

## 4. Component view

```
┌──────────────────────────── PROCESS: uvicorn ────────────────────────────┐
│                                                                          │
│  api/          FastAPI + one WebSocket ── serves ──▶ console/ (static)   │
│    │                                                                     │
│    ├─▶ orchestrator/   run lifecycle, act sequencing, envelope emission  │
│    │       │                                                             │
│    │       ├─▶ replay/     substrate adapters + virtual clock            │
│    │       ├─▶ detect/     divergence → persistence   (NO LLM)           │
│    │       ├─▶ agent/      tool loop → Diagnosis      (LLM, optional)    │
│    │       ├─▶ economics/  CostImpact                                    │
│    │       └─▶ remediate/  Runbook                                       │
│    │                                                                     │
│    └─▶ store/          DuckDB — the only stateful component              │
│                                                                          │
│  bench/        offline CLI, same detect/ code, no API                    │
└──────────────────────────────────────────────────────────────────────────┘
```

**Single process, single machine, no containers, no queue, no cache.** Justification in §7.

## 5. End-to-end sequence (the demo path)

```
operator          api/ws        orchestrator      replay   detect   agent   econ  remed
   │ open           │                │               │        │       │       │     │
   ├───────────────▶│                │               │        │       │       │     │
   │  select job_1  │                │               │        │       │       │     │
   ├───────────────▶├───start run───▶│               │        │       │       │     │
   │                │◀─SCENARIO_START┤               │        │       │       │     │
   │                │                ├──stream──────▶│        │       │       │     │
   │                │◀──SAMPLE (batched, ~10/s)──────┤        │       │       │     │
   │                │                ├─window───────────────▶│       │       │     │
   │                │                │   (baseline phase: 10 windows, silent) │     │
   │                │                │   (detection phase)   │       │       │     │
   │                │◀──ANOMALY──────┤◀──Anomaly─────────────┤       │       │     │
   │                │                ├──diagnose(anomaly)───────────▶│       │     │
   │                │                │   agent: 2-8 tool calls vs DuckDB     │     │
   │                │◀──DIAGNOSIS────┤◀──Diagnosis───────────────────┤       │     │
   │                │                ├──impact──────────────────────────────▶│     │
   │                │◀──COST (1/s)───┤◀──CostImpact──────────────────────────┤     │
   │                │                ├──runbook────────────────────────────────────▶
   │                │◀──RUNBOOK──────┤◀──Runbook───────────────────────────────────┤
   │                │◀──GROUND_TRUTH─┤   (ALWAYS after DIAGNOSIS)                   │
   │                │◀──SCENARIO_END─┤                                              │
```

**Invariant:** `GROUND_TRUTH` is emitted after `DIAGNOSIS`. The reveal only lands if the answer
precedes the confirmation. Asserted in tests.

## 6. Storage architecture

**DuckDB, embedded, single file.** One `Store` class; nothing else opens a connection.

| Table | Substrate | Grain | Rows (est.) | Populated |
|---|---|---|---|---|
| `samples` | A | worker × timestamp | ~3k/job | on run start |
| `instances` | B | instance | ~10⁶ (dev subset ~10⁵) | at startup |
| `sensor` | B | instance | same | at startup |
| `machine_metric` | B | instance | same | at startup |
| `machine_spec` | B | machine | ~10³ | at startup |
| `attribution` | B | instance (view) | — | view, not table |

**Decisions**

- **Parquet on disk, DuckDB reads directly.** No ETL step, no import wait at startup.
- **`attribution` is a VIEW**, not a materialised table. DuckDB is fast enough, and a view
  cannot go stale.
- **Substrate A is written per run and truncated on reset.** It is 3k rows; correctness beats
  cleverness.
- **No index tuning until profiling shows a need.** DuckDB is columnar; premature indexing is
  wasted hackathon time.

**Rejected:** Postgres (setup cost), SQLite (poor analytics), pandas-only (Tier B too large),
Redis (nothing to cache), ClickHouse (a server).

## 7. Deliberate non-architecture

Each of these is a thing a reviewer might expect, and each is deliberately absent.

| Omitted | Why |
|---|---|
| Message queue | One producer, one consumer, one process. A queue adds a failure mode and zero capability. |
| Container/K8s | Judges run nothing. `make demo` on a laptop is the deployment target. |
| Auth / multi-tenancy | Single local operator. |
| Caching layer | DuckDB over 3k rows is sub-millisecond. |
| Migrations | Schema is created at startup; data is read-only source files. |
| Background workers | The run *is* the workload. |
| Separate detector service | One import boundary is enough. |

**If a reviewer asks "why so simple?" the answer is that every component removed is a component
that cannot fail during a five-minute demo.**

## 8. Concurrency model

- **One asyncio event loop.** The replay stream is the only long-running task.
- **The agent call is `await`ed off-loop** (`asyncio.to_thread` around the SDK call) so sample
  streaming does not stall during the 5–15 s diagnosis.
- **DuckDB access is synchronous and single-threaded.** Wrap in `to_thread` if profiling shows
  blocking; do not add a pool.
- **Backpressure:** if the WebSocket send buffer fills, drop `SAMPLE` envelopes (they are
  redundant — the chart is a rolling window). **Never drop `ANOMALY`, `DIAGNOSIS`, `COST`,
  `RUNBOOK`, or `GROUND_TRUTH`.**

## 9. Failure model

| Failure | Behaviour | Rationale |
|---|---|---|
| LLM API unreachable | Rule-based fallback, `used_fallback=True`, `OFFLINE` chip visible | Demo must survive dead venue wifi |
| LLM returns malformed output | Retry once with a repair prompt, then fallback | One retry; do not loop on stage |
| Tool call raises | Return `{"error": ...}` into the loop | Model recovers; diagnosis continues |
| Dataset file missing | Fail fast at startup with the expected path | Better than a half-working demo |
| Ragged/degenerate window | Detector abstains, logs, continues | Measured: job_2 tail (D-23) |
| WebSocket drops | Console holds last frame, auto-reconnects | Blanking looks broken on stage |
| Cohort < 4 in a window | Abstain, emit nothing | Cross-rank stats meaningless |

**Principle: every failure degrades to a still-demoable state. Nothing raises to the terminal.**

## 10. Technology decisions

| Layer | Choice | Rejected alternative & why |
|---|---|---|
| Language | Python 3.11+ | Go — no ecosystem advantage here |
| API | FastAPI + uvicorn | Flask (no async), Django (heavy) |
| Storage | DuckDB + Parquet | see §6 |
| Stats | numpy + scipy | pandas-only — fine, but numpy is clearer for MAD |
| LLM | Anthropic SDK, tool use | LangChain — abstraction we'd fight, and a judge liability |
| Frontend | React + Vite + Tailwind v4 | Next.js (SSR unused), plain HTML (chart pain) |
| State | zustand | Context (re-renders), Redux (ceremony) |
| Charts | Recharts + 300-pt cap | uPlot/ECharts — problem solved in the data layer |

## 11. Open items blocking implementation

| Item | Blocks | Owner |
|---|---|---|
| Phase 0 re-validation under corrected rule | All detection work | **Human — needs a working shell** |
| Substrate B cohort counts (`inst_num ≥ 4`) | Whether Substrate B is viable at all | Phase 0 V-05 |
| lablab rules on pre-existing work | Everything | Human (B-01) |
| Citable GPU-hour price | Cost model | Human (B-07) |

**If V-05 shows fewer than ~500 tasks with `inst_num ≥ 4` and `task_name='worker'`, Substrate B
is not viable and §2 collapses back to detection-only.** That is the single largest open
architectural risk. See `RISK_ANALYSIS.md` R-01.
