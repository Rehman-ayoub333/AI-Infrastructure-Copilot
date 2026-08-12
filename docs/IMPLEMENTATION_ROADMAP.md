# Implementation roadmap

**For Claude Code.** Every task: difficulty · effort · dependencies · priority · success
criteria.

**Difficulty:** ▪ trivial · ▪▪ routine · ▪▪▪ needs care · ▪▪▪▪ hard, expect iteration
**Priority:** P0 demo fails without it · P1 demo is weak · P2 if time

**Do not start Phase 1 until Phase 0 passes.**

---

## Phase 0 — Validation gate

**Objective** Prove the corrected algorithm holds across the full dataset, not a 2 % sample.
**Deliverable** `bench/results/phase0.json` + updated `VALIDATION_REPORT.md`.
**Effort** 1–2 h (mostly waiting). **Priority** P0. **Blocks everything.**

| ✓ | ID | Task | Diff | Time | Deps | Success criteria |
|---|---|---|---|---|---|---|
| ✅ | V-01 | Full divergence, all windows, jobs 1–4 | ▪▪ | 20 m | shell | w0 mean divergence after t=1000 **≥ 6 %**; sustained run ≥ 3 windows — **measured 8.04 %** |
| ✅ | V-02 | Corrected rule vs job_2 control | ▪▪ | 20 m | V-01 | **zero** detections on job_2; w0 still detected in job_1 — **0 and yes** |
| ✅ | V-03 | Threshold sweep 400–900 | ▪▪ | 15 m | V-01 | **no** threshold isolates w0 — **`isolating_thresholds: []`** |
| ✅ | V-04 | CoV corpus episode count | ▪▪▪ | 30 m | — | count recorded — **76/100 jobs, 8614 windows**; rate still queried, §8b |
| ✅ | V-05 | Substrate B counts | ▪▪ | 20 m | Parquet | ≥500 → viable — **166,515. Substrate B is viable; R-01 does not fire** |
| ✅ | V-06 | Record all results; remove every `[UNVERIFIED]` | ▪ | 20 m | V-01..05 | `make validate` exits 0 — **exit 0, byte-identical across runs** |
| ✅ | V-07 | **LOUD path assertion** (added — the gate had no coverage of acceptance case 2) | ▪▪ | — | V-06 | job_1 w6 fires in t=1800–1950; job_2 fires zero. Both proven to fail when broken |

**Gate:** if V-02 or V-03 fails → **stop**, see `RISK_ANALYSIS.md` R-02.
If V-05 < 500 → drop Substrate B, see R-01.

**PHASE 0 PASSED.** All five critical assertions hold. Numbers in
`VALIDATION_REPORT.md` §6; raw output in `bench/results/phase0.json`.

---

## Phase 1 — Core backend

**Objective** A headless pipeline that detects worker 0 in job_1 and stays silent on job_2.
**Deliverable** `make replay JOB=job_1` prints a correct timeline. **This is Milestone A.**
**Effort** 22–28 h. **Priority** P0.

| ✓ | ID | Task | Diff | Time | Deps | Success criteria |
|---|---|---|---|---|---|---|
| 🔶 | T-01 | `make setup` green on clean clone | ▪▪▪ | 2–3 h | — | Python deps resolve, venv + editable install green. **`make` itself is absent on this box** and the console half (`shadcn@canary`, Tailwind v4, fonts) is **not yet run** — see note |
| ✅ | T-02 | `models.py` finalise | ▪▪ | 1.5 h | — | every `Metric` cites a column; `IncidentLabel.derived` mandatory (no default); frozen samples; **added `Anomaly.anomaly_class`** so the benchmark can split |
| ✅ | T-03 | `config.py` from validation | ▪ | 1 h | V-06 | every field documents unit + source; `resolved_detection_config()` + `log_resolved_config()`; added `clusterdata_dir` |
| ✅ | T-04 | `store.py` — schema, cohort stats | ▪▪▪ | 4 h | T-02 | window is `[start,end)`; **median/MAD not mean/stdev**; Arrow bulk insert. 100k insert ≈ 0.3 s warm — see note on the 1 s budget |
| ✅ | T-05 | `adapters/minibatch.py` | ▪▪ | 2.5 h | T-04 | job_1 → exactly 3000 samples, 10 workers × 300 ts, ts ∈ [1,2988]; **handles ragged job_2** via `CohortProfile` |
| ✅ | T-06 | `replay/engine.py` virtual clock | ▪▪ | 2 h | T-05 | deterministic under seed; sync `run()` does not sleep; only `stream()` paces |
| ✅ | T-07 | `detect/divergence.py` | ▪▪▪ | 3 h | T-04 | recounts cohort **after** dropping zero-variance ranks; guards MAD=0 and cohort-median=0; abstains with a reason |
| ✅ | T-08 | **`detect/persistence.py`** | ▪▪▪▪ | 4 h | T-07 | **all four acceptance cases pass**, and match the gate exactly on all four jobs |
| ✅ | T-09 | `detect/pipeline.py` | ▪▪ | 1.5 h | T-08 | `reset()` clears baselines; sorted by score; owns the 120 s non-overlapping window loop |
| ✅ | T-10 | `replay/cli.py` + `make replay` | ▪▪ | 2 h | T-09 | timeline prints baselines, onset, class, TTD, verdict; `JOB=` wired; Makefile made cross-platform |
| ✅ | T-11 | Tests for T-04…T-09 | ▪▪▪ | 4 h | T-09 | 66 passed / 31 skipped in **9.4 s**; lint, format and mypy all green |

**T-08 acceptance — the four cases that define the project**

| | Case | Required | Measured |
|---|---|---|---|
| ✅ | job_1 w0 | `SILENT`, onset ∈ [500, 1100] s | **onset t=600**, baseline 5.64 %, run of exactly 3, TTD 360 s |
| ✅ | job_1 w6 | `LOUD` ≈ 1800–1950 s | **t=1811–1881**, peak 2.35× cohort median; no SILENT emission |
| ✅ | job_1 w1 | **nothing** | **nothing** |
| ✅ | job_2 | **zero anomalies, whole run** | **zero**, w5 baseline +8.6 % and never flagged |

**If any of the four fails, stop and fix before proceeding.** They are the product.

**MILESTONE A REACHED.** `python -m copilot.replay.cli --job job_1` prints a correct timeline and
exits 0. Verified against `bench/results/phase0.json`: the detector and the independent gate
implementation agree on the detected-worker set for **all four jobs**.

Two things T-01 does not yet cover, both flagged rather than quietly dropped:

1. **`make` is not installed on this machine** (no binary; `choco` needs elevation). Every target
   was verified by invoking the underlying command through `.venv/Scripts/python`. The Makefile
   now detects `Scripts/` vs `bin/` so it works on both platforms once `make` exists.
2. **The console half of `make setup` has not been run** — `npm install`, `shadcn@canary`,
   Tailwind v4 and fonts are untouched. Nothing in Phase 1 needs them; Phase 7 does.

---

## Phase 2 — Benchmark

**Objective** The credibility artifact. **Deliverable** `make bench` → comparison table.
**Effort** 10–13 h. **Priority** P0. **Do this before the agent** — it is worth more.

| ✓ | ID | Task | Diff | Time | Deps | Success criteria |
|---|---|---|---|---|---|---|
| ✅ | T-12 | `bench/labels.py` derivation + README cross-check | ▪▪▪ | 3 h | T-09 | every label `derived=True` + method built from config; disagreements logged. **19 labels (13 SILENT / 6 LOUD), 0 on job_2, README agrees 4/4 jobs** |
| ✅ | T-13 | `bench/baseline.py` with 400–900 sweep | ▪▪ | 2.5 h | T-12 | reports **best-case** F1 at its own optimum. **Best is thr=820, F1=0.146, 3/19 detected, 46 control FPs.** Rising-edge alerting, ties broken in its favour |
| ✅ | T-14 | `bench/harness.py` | ▪▪▪ | 3 h | T-13 | scores split by class; job_2 FP count for both (**0 vs 46**); **7.4 s**, well under 3 min. Adds a per-job hindsight oracle |
| ✅ | T-15 | `bench/report.py` | ▪▪ | 2 h | T-14 | screenshot-ready table; embeds config + git SHA + dataset checksums; **names the conceded cases and prints the corpus skew on the same screenshot** |
| ✅ | T-16 | Tests | ▪▪ | 2 h | T-15 | TTD from onset; deadline symmetric and inclusive for both systems; rising-edge fairness; full-pipeline checks marked `integration` |

---

## Phase 3 — Attribution (Substrate B)

**Objective** Make root cause founded rather than illustrative.
**Effort** 12–16 h. **Priority** P1. **Gated on V-05 ≥ 500 cohorts.**

| ✓ | ID | Task | Diff | Time | Deps | Success criteria |
|---|---|---|---|---|---|---|
| ✅ | T-17 | CSV → Parquet conversion (one-time) | ▪▪ | 2 h | V-05 | uses `.header` names; filters applied; **477.4 MB** output (under 500 MB), 4.0 GB of CSV in ~58 s |
| ✅ | T-18 | `adapters/pai.py` cohort extraction | ▪▪▪ | 4 h | T-17 | all four filters applied; `cap_gpu>0` moved to the view so CPU-only exclusions stay distinguishable from real orphans |
| ✅ | T-19 | `attribution/context.py` | ▪▪▪ | 4 h | T-18 | **0 orphans, 0 fan-out**; `inst_id` absent from the Parquet entirely; peers require lifetime overlap. **median 47 ms, max 134 ms** (budget 200) |
| ✅ | T-20 | Substrate B cohort detection (reuse T-07/T-08) | ▪▪ | 2 h | T-19 | `cohort_outliers()` reuses the median/MAD reasoning on duration spread; MAD=0 drops the z-score only, as `divergence.py` does |
| ✅ | T-21 | Tests | ▪▪ | 2 h | T-20 | 21 passed: join integrity, fan-out, filters, peer overlap, provenance wording, latency. `integration`-marked; skip cleanly without Parquet |

**PHASE 3 COMPLETE.** Attribution assembles for a real `worker_name` in **median 47 ms / max
134 ms**, with **zero orphans and zero join fan-out**. Substrate B is viable (V-05: 166,515
cohorts against a threshold of 500), so the agent's 5 Substrate-B tools have a real backend
rather than stubs.

Build it once with `python -m copilot.replay.adapters.pai`, then the materialised
`attribution` table persists in `data/copilot.duckdb`.

---

## Phase 4 — AI agent

**Objective** Diagnosis with a visible evidence chain.
**Effort** 14–18 h. **Priority** P0.

| ✓ | ID | Task | Diff | Time | Deps | Success criteria |
|---|---|---|---|---|---|---|
| ✅ | T-22 | `agent/tools.py` — 8 tools | ▪▪▪ | 4 h | T-19 | downsampled/rounded results; `provenance`+`caveat` on every Substrate B result; errors return. **Substrate B tools omitted from the schema when attribution is absent** |
| ✅ | T-23 | `agent/prompts.py` | ▪▪▪ | 3 h | T-22 | all 8 elements; substrate rule **verbatim** and asserted verbatim in tests; prompt adapts when Substrate B is absent |
| ✅ | T-24 | `agent/diagnose.py` loop | ▪▪▪▪ | 5 h | T-23 | ≥2 calls enforced by ONE push-back; **≤5 calls**; evidence populated; ~~temperature 0~~ **removed on this model — 400**; **never raises** — 3 exception classes tested |
| ✅ | T-25 | `agent/fallback.py` | ▪▪ | 2 h | T-22 | valid `Diagnosis` for SILENT and LOUD; confidence ≤ 0.6; populated evidence chain; obeys the causation rule (never says "because") |
| ✅ | T-26 | Tests (mocked client) | ▪▪▪ | 3 h | T-25 | **46 tests**: min calls, push-back bounded to one, repair, every failure→fallback, S2/S3/S4 safety constraints, degradation without Substrate B, **tool verdict == detector verdict on all 4 jobs**, evidence renders no `None` |

**PHASE 4 COMPLETE.** On the real `job_1` worker 0 anomaly, both paths produce a valid
`Diagnosis`: the agent loop with a 3-entry evidence chain built from REAL tool results, and the
fallback with a 2-entry chain at confidence 0.45.

⚠ **The live model call is UNEXERCISED.** There is no `ANTHROPIC_API_KEY` on this machine, so
every test and the acceptance run use a scripted client. Control flow, tool results, prompts,
validation and the fallback are all real; what has never run is the API request itself and the
model's own tool selection. Set a key and run once before relying on it — that is the remaining
Phase 4 risk and it is not something tests can retire.

---

## Phase 5 — Cost & remediation

**Effort** 6–8 h. **Priority** P0 (cost) / P1 (runbook).

| | ID | Task | Diff | Time | Deps | Success criteria |
|---|---|---|---|---|---|---|
| ✅ | T-27 | `economics/cost.py` | ▪▪ | 3 h | T-24 | measured degradation; clamps at 1.0 and at 0.0; LOUD ratio read as a ratio; `estimated` set correctly; ~~**cited price**~~ → **no price was ever cited, so the meter reads in GPU-HOURS** and dollars need a price *plus* a source |
| ✅ | T-28 | `remediate/runbook.py` | ▪▪ | 3 h | T-27 | real ids in every command; `automatable` only on LOW (asserted, not assumed); verify-first below 0.5 confidence; **never names a machine without attribution** |
| ✅ | T-29 | Tests | ▪▪ | 2 h | T-28 | **57 tests**: no generic steps, clamp cases both ends, price-without-source refused, R-05 discipline in commands |

---

## Phase 6 — API

**Effort** 8–10 h. **Priority** P0.

| | ID | Task | Diff | Time | Deps | Success criteria |
|---|---|---|---|---|---|---|
| ✅ | T-30 | `api/main.py` + startup validation | ▪▪ | 2 h | T-28 | fails fast on missing data (naming the path); WARNS on absent key/attribution; logs resolved config |
| ✅ | T-31 | `orchestrator/` state machine | ▪▪▪ | 4 h | T-30 | BASELINE phase emitted 0/5…5/5; agent runs **off-loop** — asserted as SAMPLEs flowing *between* ANOMALY and DIAGNOSIS, not as "we called to_thread" |
| ✅ | T-32 | `api/ws.py` batched streaming | ▪▪▪ | 3 h | T-31 | **measured 6.1 msg/s mean, 14 peak** (budget 20); drops only `SAMPLE`; **`GROUND_TRUTH` after `DIAGNOSIS`** |
| ✅ | T-33 | `api/routes.py` + tests | ▪▪ | 2 h | T-32 | **33 tests**; ordering asserted 11 ways incl. over the socket; live and recorded diagnosis paths produce identical beats |

---

## Phase 7 — Frontend

**Objective** One screen a judge understands in five seconds.
**Effort** 26–34 h. **Priority** P0. **Make it correct in grey before beautiful.**

| | ID | Task | Diff | Time | Deps | Success criteria |
|---|---|---|---|---|---|---|
| ✅ | F-01 | Foundation: `cn`, formatters, store, `useAct` | ▪▪ | 3 h | T-33 | `act` derived by `selectAct`; **no setter exists** — asserted |
| ✅ | F-02 | **`useSampleBuffer`** ring buffer | ▪▪▪ | 3 h | F-01 | hard cap 300; **stable array reference** + version counter; **weighted** bucketed averaging — 7 tests |
| ✅ | F-03 | `useStream` + reconnect | ▪▪ | 2 h | F-02 | holds last frame on drop; re-sends the job request on reconnect |
| ✅ | F-04 | `shadcn@canary` primitives, restyled | ▪▪ | 2 h | — | 4px radius, no shadows, our tokens; unused primitives deleted |
| ✅ | F-05 | `Panel`, `StatusBar`, `CohortGrid`, `WorkerCell` | ▪▪ | 4 h | F-04 | **10 cells not 64**, rank labels visible; grid published at 10 Hz via `useTelemetry` |
| ✅ | F-06 | **`BaselinePanel`** | ▪▪▪ | 3 h | F-05 | baseline vs current for **all** workers; needed a new `baselines` payload on the phase transition |
| ✅ | F-07 | `DivergenceChart` | ▪▪▪ | 4 h | F-02 | **fixed Y domain** ±35% of cohort median; ≤300 points; onset→detection band |
| ✅ | F-08 | `DiagnosisPanel`, `ConfidenceArc`, `EvidenceChain`, `EvidenceEntry` | ▪▪▪ | 5 h | F-05 | evidence staggers 40 ms; contradictions **brighter**, not dimmer; `used_fallback` visible |
| ✅ | F-09 | `CostMeter`, `RunbookPanel`, `GroundTruthBadge` | ▪▪▪ | 4 h | F-08 | count-up; `ESTIMATED` chip; emerald exactly once — asserted |
| ✅ | F-10 | Choreography pass, acts 0–5 | ▪▪▪ | 4 h | F-09 | the three **non-events** asserted against real envelope fixtures |
| ✅ | F-11 | Hardening: profile, projector, offline, reduced-motion | ▪▪▪ | 4 h | F-10 | `CostMeter` re-render count pinned at 0 across 50 samples; reduced-motion = opacity-only; **`npm run build` green, fonts inlined** |

---

## Phase 8 — Demo & submission

**Effort** 10–12 h. **Priority** P0.

| ✓ | ID | Task | Diff | Time | Deps | Success criteria |
|---|---|---|---|---|---|---|
| ✅ | D-01 | `make demo` deterministic offline | ▪▪ | 2 h | F-11 | **3 runs byte-identical** (digest `af18e734…`, 643 envelopes); paced **105 s** vs a 5-min budget; sealed socket layer, not just an unset key; every failure path returns an exit code |
| 🔶 | D-02 | **Record backup video** | ▪▪ | 2 h | D-01 | **HUMAN REQUIRED** — shot list and narration in `demo/RECORDING_GUIDE.md`; nothing else here can capture a screen |
| ✅ | D-03 | Metrics slide from `make bench` | ▪ | 1 h | T-15 | unedited capture at `demo/slides/metrics.txt`; **`make bench` used to die with a UnicodeEncodeError on a Windows console** — fixed at D-01 |
| ✅ | D-04 | Deck per `DEMO_PLAN.md` | ▪▪ | 3 h | D-03 | **6 slides**, `demo/DECK.md`. Every number re-measured; no roadmap slide, no team slide |
| ✅ | D-05 | README + repro instructions | ▪▪ | 2 h | D-01 | **verified on a real clean clone** in 5 commands |
| ✅ | D-06 | `scripts/preflight.sh` passes fully | ▪ | 2 h | D-04 | **0 PENDING**; every previously-stubbed check now runs |
| ✅ | D-07 | Submission checklist | ▪ | 1 h | D-06 | `demo/SUBMISSION.md`; open items named, not hidden |

**D-01 found four defects, all now fixed and all invisible to the existing gate:**

| Defect | Why the tests missed it |
|---|---|
| COST cadence was WALL-CLOCK, so the envelope count varied run to run | no test compared two runs |
| `insert_samples` appends and the demo store is a FILE — a second run doubled every row | the detector windows the in-memory batch and never reads back; **the agent's tools do** |
| `make bench` died with `UnicodeEncodeError` on a cp1252 console | the report was only ever run through a pipe |
| structlog wrote ISO-timestamped JSON to **stdout**, which no deterministic run can survive | nothing captured stdout |

**D-05 found two more, both in the quickstart itself:** `make data-synthetic` was step 4 of five
and invoked a module that has been a "REMOVED" docstring for weeks, and `make setup` was step 2
on a machine where `make` does not exist. Setup now lives in `scripts/setup.sh`; both data
targets are deleted.

**PHASE 8 COMPLETE except D-02**, which needs a screen, a human and a voice. Everything that
could be prepared for it is: `demo/RECORDING_GUIDE.md` has the shot list, the capture settings,
the four sentences that must be said aloud, and the fallback if the console misbehaves mid-take.

`scripts/preflight.sh` now runs **13 checks with 0 PENDING**, and names the four things only a
human can confirm rather than ticking them silently.

---

## Effort summary

| Phase | Hours | Priority |
|---|---|---|
| 0 Validation | 1–2 | P0 gate |
| 1 Core backend | 22–28 | P0 |
| 2 Benchmark | 10–13 | P0 |
| 3 Attribution | 12–16 | P1 |
| 4 Agent | 14–18 | P0 |
| 5 Cost & remediation | 6–8 | P0/P1 |
| 6 API | 8–10 | P0 |
| 7 Frontend | 26–34 | P0 |
| 8 Demo | 10–12 | P0 |
| **Total** | **109–141 h** | |

**Solo across 7 days = 16–20 h/day. Not viable.** Either recruit two people or cut now.

---

## Scope triage — decide day 1, not day 5

| Cut | Saves | Lose | When |
|---|---|---|---|
| Phase 3 attribution | 12–16 h | Root-cause becomes illustrative; agent still explains from Substrate A | **First cut.** Also automatic if V-05 fails. |
| Runbook (T-28) → static templates | 3 h | Less impressive, still concrete | Second |
| CoV corpus (V-04 + labels) | 4 h | Smaller corpus; report per-case | Third |
| Frontend acts 4–5 polish | 4 h | Softer payoff | Late, cheap to restore |
| Substrate B entirely | 20 h | Scale story gone | Last resort |

**Never cut:** T-07 divergence · **T-08 persistence** · T-12–T-15 benchmark · T-24 agent loop ·
T-27 cost · F-06 BaselinePanel · F-07 chart · D-01 offline demo · D-02 backup video.

**F-06 is on the never-cut list deliberately.** Without `BaselinePanel` the central insight —
why we stay silent on the always-slow worker — is invisible and must be explained in words.
On screen it is self-evident, and it is the segment that separates this from a threshold tool.

---

## Critical path

```
V-01..V-06 → T-02 → T-04 → T-05 → T-07 → T-08 → T-10   [Milestone A: headless proof]
                                              ↓
                                    T-12 → T-14 → T-15  [Milestone B: benchmark]
                                              ↓
                                    T-22 → T-24         [Milestone C: agent]
                                              ↓
                              T-31 → T-32 → F-02 → F-07 → F-10  [Milestone D: the clip]
                                              ↓
                                          D-01 → D-02   [Milestone E: safe to demo]
```

**Record the backup video the moment Milestone D lands.** Not on the last day.
