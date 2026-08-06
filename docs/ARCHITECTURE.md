# Architecture

Read this before touching `src/`. It explains *why* the boundaries are where they are, which is
the part that prevents Claude Code from quietly reorganizing things.

---

## 1. Data flow — two tiers

Rebuilt against the real dataset. **The main PAI trace has no time-series telemetry** (it is
per-instance lifetime aggregates), so detection and attribution run on different substrates.
See `DATA_ANALYSIS.md` §1 and `DECISIONS.md` D-16.

```
┌── TIER A — DETECTION (mini-batch-time, ~10 MB, real per-second time series) ────────────┐
│                                                                                         │
│  job_N_norm.csv ──→ adapters/minibatch ──→ TelemetrySample ──→ DuckDB                   │
│  (worker,time,          (melt; ts = WALL-CLOCK SECONDS)            │                    │
│   batch_time_norm)                                                 ▼                    │
│                                                    detect/divergence.py  (median/MAD)   │
│                                                                    │                    │
│                                                                    ▼                    │
│                                                    detect/persistence.py                │
│                                          silent  = >8% for >=3 consecutive windows      │
│                                          loud    = single sample >1.5x cohort median    │
│                                          score   = PERSISTENCE x MAGNITUDE              │
│                                                                    │                    │
│                                                                 Anomaly                 │
└────────────────────────────────────────────────────────────────────┼────────────────────┘
                                                                     │
┌── TIER B — ATTRIBUTION (main PAI trace, per-instance aggregates) ───▼────────────────────┐
│                                                                                          │
│  instance ⋈ sensor ⋈ machine_metric ⋈ machine_spec    (join on worker_name / machine)    │
│                              │                                                           │
│                              ▼                                                           │
│              attribution/context.py  →  causal context for the suspect:                  │
│                  machine_num_worker · machine_load_1 · machine_cpu_iowait                │
│                  peers sharing machine · peers sharing machine+gpu_name                  │
│                  plan_gpu vs gpu_wrk_util · gpu_type (MISC vs V100)                      │
│                              │                                                           │
│                              ▼                                                           │
│              agent/diagnose.py  — LLM tool loop, queries the above, hypothesise/test     │
│                              │                                                           │
│                          Diagnosis (fault_class, culprit, confidence, evidence)          │
│                              │                                                           │
│              ┌───────────────┴───────────────┐                                           │
│              ▼                               ▼                                           │
│      economics/cost.py                remediate/runbook.py                               │
│      (real seconds x cohort            (avoid machine / raise plan_gpu /                  │
│       x degradation; plus               pin gpu_type / rebalance co-tenants)              │
│       reclaimable GPU-hours)                  │                                          │
│              └───────────────┬───────────────┘                                           │
└──────────────────────────────┼───────────────────────────────────────────────────────────┘
                               ▼
                             api/  ── one WebSocket, one envelope ──→ console/ (React)
```

**The two tiers share no join key.** `mini-batch-time` and the main trace are separate
releases from the same cluster. Tier B supplies *plausible causal context*, not a verified
link to the Tier A worker. **Never present them as joined** — say "context from the same
cluster" and mean it.

Separately, `bench/` drives Tier A headlessly over derived labels and scores it against a
swept threshold baseline, **reporting loud and silent classes separately**.

---

## 2. Module contracts

### `models.py` — the data contract

Every shape that crosses a module boundary is defined here and nowhere else. If you find
yourself writing a dict with ad-hoc keys to pass between modules, stop and add a model.

Core types: `TelemetrySample`, `Window`, `Anomaly`, `Evidence`, `Diagnosis`, `CostImpact`,
`RemediationStep`, `Runbook`, `IncidentLabel`, `Scenario`.

### `config.py` — all tunables

Pydantic-settings, loaded from env. Every threshold, price, and window size lives here as a named
field with a docstring giving its unit and the reasoning behind the default. **No magic numbers
anywhere else in the codebase.**

### `store.py` — DuckDB access

Thin wrapper. Owns the schema, exposes windowed query helpers used by both detectors and agent
tools. **Why DuckDB:** columnar analytics over millions of telemetry rows with zero server setup,
which matters when the demo has to run offline on a laptop. Not Postgres (setup cost), not
pandas-only (won't hold the trace volume comfortably).

### `replay/` — sources and the clock

- `adapters/` — one file per dataset. Each exposes `iter_samples() -> Iterator[TelemetrySample]`.
  Adapters absorb all schema ugliness so nothing downstream knows which dataset it came from.
- `engine.py` — the virtual clock. **The only place in `src/copilot/` allowed to call
  `time.time()`.** Everything else receives timestamps. This is what makes runs deterministic
  and replayable at 60× speed.
- `scenarios.py` — synthetic fault injection (`nic_degradation`, `thermal_throttle`,
  `silent_straggler`, `ecc_storm`, `healthy`). These ship first and always work, so the demo is
  never blocked on a dataset download.
- `fetch.py` — dataset download + preprocessing CLI.

### `detect/` — statistical, no LLM

Each detector implements `Detector.evaluate(window: Window) -> list[Anomaly]`.

- `straggler.py` — cross-rank iteration-time divergence. The headline detector: finds the one
  slow rank in a synchronous collective. Uses robust z-score against the cohort median, because
  the mean is dragged by the very outlier we're hunting.
- `thermal.py` — utilization-normalized thermal drift. Raw temperature is useless (a hot GPU
  doing hot work is fine); temperature *per unit of work* is the signal.
- `collective.py` — NCCL/allreduce latency outliers per link.
- `pipeline.py` — runs all detectors over each window, dedupes, ranks by score.

**Why no LLM here:** these run on every window continuously. An LLM call per window is both too
slow and too expensive to be honest about, and these checks are exactly the kind of thing
statistics does better than language models. Say this on stage.

### `agent/` — the LLM tool-use loop

`diagnose.py` takes an `Anomaly` and returns a `Diagnosis`. It is a genuine agent loop, not a
single prompt: the model is given telemetry-query tools and must gather evidence before
concluding.

Tools in `tools.py`:

| Tool | Purpose |
|---|---|
| `query_metric_window` | Fetch a metric for a node/rank over a time range |
| `compare_ranks` | Side-by-side of the suspect rank vs. cohort |
| `get_topology_neighbors` | What shares a switch/rack/NVLink domain with this device |
| `get_recent_events` | Scheduler + syslog events near the anomaly |
| `get_job_context` | Job size, parallelism strategy, step number, checkpoint cadence |

Loop: hypothesis → call tool → evaluate → refine or conclude. Bounded by
`AGENT_MAX_TOOL_CALLS`. Every tool call and its result is recorded into `Diagnosis.evidence` so
the console can render the reasoning chain — **the evidence chain is a demo asset, not a debug
artifact.**

`fallback.py` — deterministic rule-based diagnosis used when `COPILOT_AGENT_ENABLED=false` or the
API is unreachable. Guarantees the demo runs offline. Not as good; always available.

### `economics/cost.py`

`CostImpact` = gpu_count × usd_per_gpu_hour × degradation_factor, plus projected loss if
undetected until the next checkpoint. Degradation factor is *measured* from the telemetry, never
assumed. If any input is estimated, the model carries `estimated=True` and the UI must show it.

### `remediate/runbook.py`

`Diagnosis` → ordered `RemediationStep`s with concrete device IDs, step numbers, and shell
commands. Each step carries a `risk` level and an `automatable` flag. Only `automatable` and
low-risk steps are eligible for the guarded execute path.

### `api/`

- `main.py` — FastAPI app, CORS for the Vite dev server, lifespan opens/closes DuckDB
- `routes.py` — REST: scenarios, incident history, benchmark results
- `ws.py` — WebSocket streaming the live event feed (samples, anomalies, diagnoses, cost ticks)

One WebSocket, one message envelope: `{type, ts, payload}`. The console switches on `type`.

### `bench/`

- `harness.py` — replay each labeled incident, record time-to-detect and correctness for both us
  and the baseline
- `baseline.py` — naive threshold alerting, the thing every team actually runs today. **Implement
  it fairly.** A strawman baseline destroys the credibility of the whole benchmark, and this
  audience will notice.
- `report.py` — render results to a table

---

## 3. Decisions and their rationale

| Decision | Why | What we gave up |
|---|---|---|
| DuckDB, not Postgres/ClickHouse | Zero setup, embedded, fast analytics, works offline | Multi-writer concurrency (don't need it) |
| Statistical detection, LLM only for diagnosis | Cost, latency, and honesty about what LLMs are good at | Detecting truly novel anomaly types |
| Replay over live cluster | Real labeled incidents, deterministic demo, no cloud dependency | "It's live!" drama — bought back with one optional real node |
| Pydantic everywhere | Serialization to the console is free; contracts are enforced | Minor overhead, irrelevant at this scale |
| One WebSocket, one envelope | Frontend stays trivially simple | Fine-grained subscriptions |
| Single-page console, no router | All demo attention on one screen | Navigable multi-view UI |
| Virtual clock in one module | Deterministic, seekable, speed-adjustable replay | Slightly awkward to thread timestamps through |

---

## 4. Testing strategy

| Layer | Approach |
|---|---|
| Adapters | Golden-file: a small committed trace fragment → expected `TelemetrySample` list |
| Detectors | Synthetic windows with known injected faults; assert detection + score ordering. **Also assert no detection on `healthy`** — false positives are the failure mode that kills credibility. |
| Agent | Mock the LLM client; assert the loop makes ≥2 tool calls and populates the evidence chain. Real-API tests are `@pytest.mark.llm`. |
| Cost | Pure function, table-driven cases |
| Runbook | Snapshot test on generated steps |
| API | `TestClient`, plus one WebSocket smoke test |
| End to end | `@pytest.mark.integration` — one scenario start to finish |

`make test-fast` must stay under 10 seconds or it stops being run.

---

## 5. Sequencing note

Build in this order — each stage is demoable on its own, so you always have something to show:

1. models + config + store *(nothing to demo, but everything depends on it)*
2. synthetic scenarios + replay engine → **demoable: a stream of telemetry**
3. straggler detector → **demoable: it finds the injected fault**
4. cost model → **demoable: the dollar meter**
5. agent + evidence chain → **demoable: the actual pitch**
6. runbook → **demoable: the action**
7. console → **demoable: the thing judges see**
8. benchmark → **the credibility artifact**
9. real dataset adapter → upgrade from synthetic to real
10. polish + video

Do not build the console before the pipeline works headlessly. `make replay` printing a correct
timeline is the milestone that de-risks everything else.
