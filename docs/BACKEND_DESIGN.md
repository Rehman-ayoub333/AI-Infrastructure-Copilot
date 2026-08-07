# Backend design

**Owns:** process model, API surface, orchestration, concurrency, observability.
**Companion to:** `API.md` (wire contract), `MODULE_SPECIFICATIONS.md` (module internals).

---

## 1. Process model

**One process. One event loop. No workers, no queue, no container.**

```
uvicorn copilot.api.main:app --port 8000
   ├── lifespan startup
   │     ├── configure structlog
   │     ├── Store(db_path) → schema + register Parquet views
   │     ├── validate dataset paths exist  ← FAIL FAST here, not mid-demo
   │     └── log resolved config (catches env-var typos)
   ├── HTTP routes      (thin — no logic)
   ├── WebSocket route  (one)
   └── lifespan shutdown → close Store
```

**Justification:** every component removed is a component that cannot fail during a five-minute
demo. See `SYSTEM_DESIGN.md` §7.

---

## 2. API surface

| Method | Path | Purpose | Notes |
|---|---|---|---|
| GET | `/health` | liveness | returns version + dataset presence |
| GET | `/api/jobs` | list Substrate A jobs | `job_2` **first** — the control is a feature |
| POST | `/api/run` | start a run | `{job, seed, speed}` → `{run_id}` |
| POST | `/api/stop` | halt current run | idempotent |
| GET | `/api/incidents?limit=` | past anomalies + diagnoses | for the artifact view |
| GET | `/api/bench/latest` | benchmark results | renders the table live |
| GET | `/api/attribution/{worker_name}` | Substrate B context | debug + console drill-down |
| WS | `/ws/stream` | the live event stream | **one socket, one envelope** |

Routes are thin. **All logic lives in `orchestrator/`.** A route that computes anything is a
bug — it makes the logic untestable without HTTP.

---

## 3. Orchestrator — the run state machine

```
IDLE ──POST /api/run──▶ LOADING ──▶ BASELINE ──▶ DETECTING ──▶ DIAGNOSING
                                                       ▲            │
                                                       └────────────┤
                                                                    ▼
                                              REPORTING ──▶ COMPLETE ──▶ IDLE
```

| State | Emits | Duration | Notes |
|---|---|---|---|
| LOADING | `SCENARIO_START` | < 1 s | job into `samples` |
| BASELINE | `SAMPLE` | 10 windows | **detection deliberately silent** — establishing per-worker baselines (D-22) |
| DETECTING | `SAMPLE` | rest of run | windows → pipeline |
| DIAGNOSING | `ANOMALY`, `COST`*, `DIAGNOSIS` | **51–75 s measured** | **streaming continues** — agent runs off-loop |
| REPORTING | `COST`, `RUNBOOK`, `GROUND_TRUTH` | ~2 s | ground truth **last** |
| COMPLETE | `SCENARIO_END` | — | |

**The BASELINE state is a demo asset, not just a mechanism.** The console shows
`ESTABLISHING BASELINE — 10 windows` and the presenter says *"it's learning what normal looks
like for each worker — that's why it won't page you about the one that's always been slow."*
A mechanism the audience can see is worth more than one they must be told about.

---

## 4. Concurrency

| Concern | Approach |
|---|---|
| Replay stream | single asyncio task |
| Agent call | `asyncio.to_thread(...)` — **must not stall sample streaming** |
| DuckDB | synchronous, single-threaded; `to_thread` only if profiling shows blocking |
| Multiple clients | supported (broadcast), but the demo uses one |
| Concurrent runs | **rejected** — one at a time; `POST /api/run` while running returns 409 |

**Why the agent must be off-loop:** diagnosis takes a **measured 51–75 s** (AI_AGENT_DESIGN
§11b), not the 5–15 s guessed here originally. If it blocks the loop, the chart freezes for over
a minute at exactly the moment a judge is watching most closely, and it reads as a crash.

**`asyncio.to_thread` alone is not sufficient, and the first implementation proved it.** The
call was correctly wrapped, but it was `await`ed *after* the sample stream had finished — so
nothing was left to protect and the off-loop execution bought nothing. The diagnosis is now
started as a task the moment the anomaly fires and collected at a later tick, so SAMPLE
envelopes keep flowing for the full duration. `tests/test_api.py::TestAgentRunsOffLoop` asserts
the property (samples appear *between* ANOMALY and DIAGNOSIS) rather than the mechanism.

---

## 5. WebSocket

**One socket. One envelope shape.** `{type, ts, payload}` — the console switches on `type`.
Unknown types are ignored silently (forward-compatible).

### Batching — the single most important backend performance decision

At speed 60 with 10 workers, the raw rate is ~60 samples/s. Sending one envelope each is
wasteful; at Substrate B scale it would be fatal.

```
accumulate samples for 100 ms
  → emit ONE SAMPLE envelope containing:
      { tick_ts, cohort_median, suspect_rank, suspect_value, workers[] }
```

Target **≤ 20 messages/second**. Fix this in the backend before touching the frontend buffer —
it is cheaper here.

**MEASURED on a full job_1 run at speed 60:** 316 envelopes over 52.2 s wall clock —
**6.1 msg/s mean, 14 msg/s peak** over any 1-second window. Inside budget with headroom for the
cost ticker. `TICK_S = 0.1` in `orchestrator/run.py` is the knob.

Batching lives in the **orchestrator**, not here, so the sequence a test asserts is byte-for-byte
the sequence the socket sends. A test speed high enough to make the batch span exceed the job
duration silently disables it — that happened, and `TEST_SPEED` carries the warning.

### Backpressure

| Envelope | Droppable? |
|---|---|
| `SAMPLE` | **yes** — chart is a 300-point rolling window, tolerates gaps |
| everything else | **no** — each is a demo beat |

### Ordering invariant

`GROUND_TRUTH` **after** `DIAGNOSIS`. Asserted in `tests/test_api.py`. The reveal only lands if
the answer precedes the confirmation, and a refactor must not be able to silently break it.

That assertion previously existed as `pytest.skip("T-28")` — a stub counting as coverage for the
demo's most load-bearing rule. It is now eleven real assertions over the actual envelope
sequence, including one over the socket.

**`COST` is the exception to the sequence.** It ticks from DETECTION, so it appears before
`DIAGNOSIS` and repeats. Waste is computed from measured degradation, which exists the moment the
detector fires — *"we found it, and here is the money burning while the agent works out why"* is
both a better beat and the honest one, because the burn really did start at onset.

---

## 6. Configuration & startup validation

At startup, **fail fast and loudly** on:

1. Missing dataset paths (print the exact expected path)
2. Missing Parquet for Substrate B (print the conversion command)
3. `ANTHROPIC_API_KEY` absent → **warn, do not fail**; log `agent_enabled=false`
4. Log the **resolved** config as JSON — catches env-var typos that silently use defaults

**Rationale:** a backend that starts successfully and then fails mid-demo is far worse than one
that refuses to start with a clear message.

---

## 7. Observability

`structlog`, JSON to stdout. Every log line carries `run_id`; anomaly/diagnosis lines carry
`anomaly_id` and `diagnosis_id` so one incident is followable end to end.

| Event | Level | Fields |
|---|---|---|
| run start | info | run_id, job, seed, speed |
| baseline complete | info | per-worker baseline divergences |
| anomaly | **warn** | anomaly_id, rank, class, divergence, delta, run_length |
| agent tool call | debug | tool, args, latency_ms |
| diagnosis | **warn** | diagnosis_id, fault_class, confidence, n_tool_calls, used_fallback |
| fallback triggered | **error** | reason |
| window skipped | debug | reason (`cohort<4`, `zero_variance`) |

**Log the skipped windows.** When the detector mysteriously finds nothing, this is the first
place to look, and job_2's ragged tail guarantees it will happen.

---

## 8. Error handling

| Failure | HTTP/WS | Internal |
|---|---|---|
| Job not found | 404 | — |
| Run already active | 409 | — |
| Dataset missing | 503 | logged at startup |
| Agent unavailable | — | fallback, `ERROR` envelope `recoverable=true` |
| Tool raises | — | `{"ok": false}` into the loop |
| Detector raises | — | log, skip window, **continue the run** |
| Unhandled | 500 + `ERROR` envelope | never a bare traceback to the client |

**Rule: no exception may terminate a run.** Every path degrades to a still-demoable state.

---

## 9. Testing strategy

| Layer | Approach | Marker |
|---|---|---|
| Models | constraint violations raise | — |
| Store | roundtrip; **100k insert < 1 s**; zero orphan joins | — |
| Divergence | known windows → expected divergence; ragged and zero-variance handling | — |
| **Persistence** | **synthetic divergence sequences** — the only sane way to test baseline/delta/run-length logic | — |
| Agent | mocked client: ≥2 tool calls, evidence populated, fallback on error | — |
| Cost | table-driven, incl. clamp and estimated-flag cases | — |
| API | TestClient; **envelope ordering assertion** | — |
| End-to-end | job_1 → w0 SILENT + w6 LOUD; job_2 → zero | `integration` |

`make test-fast` must stay under 10 s or it stops being run.

---

## 10. Failure cases and future work

**Failure cases**
- Unbatched samples → browser drowns, frames drop during the reveal
- Agent on-loop → chart freezes mid-diagnosis, reads as a crash
- Route containing logic → untestable without HTTP
- Silent env-var typo → wrong thresholds, invisible
- `GROUND_TRUTH` emitted early → the demo's central beat is destroyed

**Future**
- Multi-run comparison endpoint
- Server-sent events fallback if WebSocket is blocked by venue networking
- Persist runs for a post-hoc incident browser
- Substrate B streaming mode (batch cohorts replayed as a pseudo-timeline)
