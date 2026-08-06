# TASKS

**Single source of truth for what to build next.** Rebuilt against the real dataset.

Rules: work top to bottom · tick the box in the change that completes it · new ideas go to the
Icebox, not into the build · a task is done only when `make check` is green **and** its feature's
criteria in `FEATURES.md` pass.

Legend: `[ ]` todo · `[~]` in progress · `[x]` done · `[!]` blocked

---

## Phase −1 — BLOCKERS. Resolve before any code.

- [ ] **B-01** **lablab rules on pre-existing work.** This repo was scaffolded ~5 weeks early.
      Fine / fine-as-boilerplate / disqualifying? Find out before investing more.
- [x] **B-02** ~~Data go/no-go gate~~ — **DONE.** See `DATA_ANALYSIS.md` and `VALIDATION.md`.
      Verdict: dataset usable, core claim validated, fault vocabulary rebuilt.
- [ ] **B-03** **Form a team.** On-site assignment requires one; scope requires 2–3 people.
- [ ] **B-04** Watch for sponsor tracks + the Track Selection Form.
- [ ] **B-05** **Reconcile scope with capacity.** See Scope triage below.
- [ ] **B-06** **Free disk space (~15–20 GB) and verify the environment.** The Linux sandbox
      cannot start. This blocks all computation, the dev dataset, and `VALIDATION.md` §6.
- [ ] **B-07** Source a citable public GPU-hour price (V100 / T4). `$2.50` is a placeholder.

## Phase 0 — Validate before building (hours 0–4)

**`VALIDATION.md` §6 item 1 must pass before any detector code.** Seven slices are consistent
and the figure corroborates them, but 7 of 300 windows is a sample.

- [ ] **V-01** Compute per-window divergence for **all 300 windows** of `job_1`. Confirm
      worker 0 sustains ~10 % from t≈1000 onward. **If it doesn't, stop and reassess.**
- [ ] **V-02** Run the proposed 8 % / 3-window setting against `job_2`. **Must yield zero
      detections.** If not, recalibrate before building.
- [ ] **V-03** Threshold sweep 400–900 on `job_1`. Record the baseline's best-case operating
      point and confirm it cannot isolate worker 0.
- [ ] **V-04** Melt `coefficient_variation.csv`; count candidate episodes across the 100 jobs.
- [ ] **V-05** Tier B counts: `status='Failed'`, tasks with `inst_num ≥ 4`, `gpu_type` mix.
- [ ] **V-06** Record all results into `VALIDATION.md` §6, replacing every `[UNVERIFIED]`.

> **Milestone 0:** every assumption in `VALIDATION.md` is measured. Only now write code.

## Phase 1 — Foundation (hours 4–12)

- [ ] **T-01** `make setup` works on a clean clone. Fix dependency resolution,
      `shadcn@canary` + Tailwind v4, Fontsource imports, WSL paths. Budget 2–3 h.
- [ ] **T-02** `models.py` — already rebuilt; verify every `Metric` maps to a named column and
      every `FaultClass` has evidence. Add `IncidentLabel.derived` + `derivation_method`.
- [ ] **T-03** `config.py` — apply the calibrated values from `VALIDATION.md` §4:
      `straggler_min_divergence_pct=8.0`, **`straggler_persistence_windows=3`** (new),
      `window_size_s=120`, `loud_transient_multiplier=1.5`.
- [ ] **T-04** `store.py` — DuckDB schema, windowed queries, `worker_cohort_stats`
      (median + MAD), default filters for `gpu_wrk_util=0` and `cap_gpu=0`.
- [ ] **T-05** `tests/test_models.py` + `tests/test_store.py`.

## Phase 2 — Tier A replay (hours 12–18)

- [ ] **T-06** `replay/adapters/minibatch.py` — load `job_N_norm.csv` (**has a header row**),
      melt to `TelemetrySample`. `ts` = **wall-clock seconds**.
- [ ] **T-07** `replay/engine.py` — virtual clock, deterministic, speed multiplier.
- [ ] **T-08** `replay/cli.py` + `make replay JOB=job_1`.
- [ ] **T-09** Tests: `job_1` yields exactly 3,000 samples, 10 workers × 300 timestamps,
      ts ∈ [1, 2988], no ragged cohorts.

> **Milestone A:** `make replay JOB=job_1` prints a real telemetry timeline.

## Phase 3 — Detection (hours 18–30)

- [ ] **T-10** `detect/base.py` — `Detector` protocol, `Window` assembly.
- [ ] **T-11** `detect/divergence.py` — cohort median/MAD, modified z-score, 8 % floor,
      abstain below 4 workers, guard MAD == 0.
- [ ] **T-12** **`detect/persistence.py`** — the scorer. Silent = >8 % for ≥3 consecutive
      windows; loud = single sample >1.5× median. **Score = persistence × magnitude.**
- [ ] **T-13** `detect/pipeline.py` — run, dedupe, rank.
- [ ] **T-14** Tests: worker 0 → silent · worker 6 → loud · **worker 1's t=501 spike NOT
      flagged silent** · worker 0 ranked above worker 1 · **zero detections on job_2**.

> **Milestone B:** both anomalies found in `job_1` and correctly classified; `job_2` silent.

## Phase 4 — Labels & benchmark (hours 30–42)

- [ ] **T-15** `bench/labels.py` — derive labels by the published method, cross-check against
      README prose, log disagreements. Mark `derived=True`.
- [ ] **T-16** `bench/baseline.py` — static threshold **with a 400–900 sweep**, reporting the
      baseline's best-case operating point.
- [ ] **T-17** `bench/harness.py` — score both systems, **split by class**, plus the job_2
      false-positive count.
- [ ] **T-18** `bench/report.py` — the two-class comparison table.
- [ ] **T-19** Tests: TTD measured from derived onset · deadline applied symmetrically ·
      baseline credited for the loud class.

> **Milestone C — the credibility artifact.** `make bench` produces the table the pitch rests on.

## Phase 5 — Tier B attribution (hours 42–54)

- [ ] **T-20** `replay/adapters/pai.py` — main-trace loaders. **No header row**;
      `header=None, names=<from .header>`. Filter `task_name=='worker'`, `cap_gpu>0`.
- [ ] **T-21** `attribution/context.py` — join instance ⋈ sensor ⋈ machine_metric ⋈ spec by
      `worker_name`/`machine`. **Never join on `inst_id`** — it is a job id.
- [ ] **T-22** Co-location and GPU-sharing peer lookup.
- [ ] **T-23** Tests: zero orphan joins · plan-vs-actual gap · `MISC` detection.

## Phase 6 — Agent (hours 54–70)

- [ ] **T-24** `agent/tools.py` — the six real-data tools (`DATA_ANALYSIS.md` §10).
- [ ] **T-25** `agent/prompts.py` — SRE role, evidence-before-conclusion, calibrated confidence.
- [ ] **T-26** `agent/diagnose.py` — bounded loop, evidence chain.
- [ ] **T-27** `agent/fallback.py` — deterministic offline path.
- [ ] **T-28** Tests (mocked LLM): ≥2 tool calls · evidence populated · graceful fallback.

## Phase 7 — Cost & runbook (hours 70–78)

- [ ] **T-29** `economics/cost.py` — measured degradation × cohort size × **real seconds**.
      Tier B: reclaimable GPU-hours from `plan_gpu` vs `gpu_wrk_util`.
- [ ] **T-30** `remediate/runbook.py` — per fault class, real ids.
- [ ] **T-31** Tests.

## Phase 8 — API (hours 78–86)

- [ ] **T-32** `api/main.py` · **T-33** `api/ws.py` (batched) · **T-34** `api/routes.py`
- [ ] **T-35** Tests incl. the `GROUND_TRUTH` after `DIAGNOSIS` ordering assertion.

## Phase 9 — Console (hours 86–108)

Unchanged from the design spec except cohort size. **Read `DESIGN.md` and `FRONTEND.md` first.
Make it correct in grey before you make it beautiful.**

- [ ] **F-01…F-09** Foundation — `cn()`, formatters, store, **sample buffer**, stream, countUp,
      act selectors, `shadcn@canary` primitives, offline font check.
- [ ] **F-10…F-24** Panels in grey. **`FleetGrid` renders 10 workers, not 64.**
      `DivergenceChart` uses a **fixed Y domain** — 10 % must look like 10 %.
- [ ] **F-25…F-30** Choreography: nominal → detection → reasoning → impact → action →
      confirmation.
- [ ] **F-31…F-35** Hardening: profile, projector check, reduced motion, disconnect, offline.

> **Milestone D:** the 20-second clip exists. Record it immediately.

## Phase 10 — Ship (final day)

- [ ] **T-36** `make demo` offline, deterministic, < 5 min. **Hero is worker 0, not worker 6.**
- [ ] **T-37** Record the backup video. Non-negotiable.
- [ ] **T-38** README verified on a clean clone.
- [ ] **T-39** Deck: hook → problem → live demo → architecture → **the threshold arithmetic
      from `VALIDATION.md` §3** → benchmark table → unit economics → ask.
- [ ] **T-40** Submit **two hours early**.

---

## Scope triage — decide at B-05, not on day 5

| Cut | Saves | Lose | Verdict |
|---|---|---|---|
| FT-19 Tier B duration detector | 8 h | A second detection axis | **Cut first.** Already P2. |
| FT-20 dev dataset generator | 6 h | Slower iteration on Tier B | Cut if Tier B is small |
| FT-18 CoV corpus | 8 h | Corpus drops to ~10 episodes | Painful but survivable |
| Tier B entirely (FT-09, FT-19) | 24 h | **Attribution.** Diagnosis becomes description. | **Last resort** — this is what makes it root-cause analysis |
| Console acts 4–5 polish | 6 h | Softer payoff | Cut late, cheap to restore |

**Never cut:** FT-04 divergence · FT-05 persistence · FT-08 benchmark · FT-10 agent ·
FT-12 cost · FT-17 offline demo. Those six are the project.

---

## Icebox

Predictive failure warning · checkpoint optimizer · topology map · auto post-mortem ·
closed-loop remediation · multi-cluster federation · OpenTelemetry ingest · power-aware
scheduling · synthetic scenario suite (demoted — real data now carries the demo) ·
`cluster-trace-gpu-v2023` integration
