# CLAUDE.md — AI Infrastructure Copilot

> This file is the contract between the human and Claude Code.
> **Read this file completely before writing any code. Re-read it when starting a new session.**

---

## 1. What we are building

An **autonomous SRE agent for GPU training fleets.**

It ingests cluster telemetry, detects silent degradation that threshold alerting misses,
root-causes it to a specific node/rank/device, quantifies the dollars being burned, and
emits an executable remediation runbook.

**One-line pitch:** *"Two out of five large training jobs fail before they finish. We built the
on-call engineer that catches the failures no threshold can see — minutes instead of never."*

> **The pitch used to end "in ninety seconds instead of nine hours."** That number was inherited
> from the synthetic-scenario era and does not survive the real data: non-overlapping 120 s
> windows with 3-window persistence give a **measured TTD of 360 s**, and the threshold baseline
> is *faster* on the cases it detects. Speed is not the claim and never was — the baseline does
> not detect the silent case **at any threshold**, so the comparison is detection versus no
> detection. `VALIDATION_REPORT.md` §8c. Do not put a TTD other than 360 s on a slide.

**Context:** hackathon submission for the AI Infra Summit Hackathon (online build Sept 10–16, 2026).
Judging criteria, in the order we optimize for:

1. Application of Technology
2. Presentation
3. Business Value
4. Originality

---

## 2. Non-negotiable rules

These exist because violating them has a specific, known cost. Do not violate them without the
human explicitly overriding.

0. **Every claim must trace to a measured number.** No threshold, cost figure, or capability
   claim goes in without a source in `docs/VALIDATION.md` or `docs/DATA_ANALYSIS.md`. If you
   cannot cite where a number came from, it does not ship. This rule exists because two earlier
   assumptions — the failure labels and the identity of the straggler — were both wrong, and
   only measurement caught them.
1. **The LLM is NOT in the hot path.** Detection is statistical (numpy/scipy). The LLM only runs
   *after* a detector fires, to correlate and explain. This is a deliberate architectural choice
   we defend on stage — never "just ask the LLM to find anomalies."
   - **Persistence, not magnitude.** Silent stragglers are found by sustained divergence over
     ≥3 consecutive windows. A magnitude-only detector ranks a healthy transient above the real
     straggler — measured, see D-20.
   - **The demo hero is worker 0, not worker 6.** The dataset README points at worker 6; that
     anomaly is loud and any threshold catches it. See D-21.
2. **No chat interface as the primary UI.** A chat-first product reads as a wrapper. The primary
   UI is a single dense operator console.
   - **Nominal is unlit.** Healthy is grey, not green. Five semantic colours, one meaning each.
   - **All motion is diegetic.** If an animation would look identical with no data flowing,
     delete it.
   - **No glassmorphism, gradients, blur, or 3D.** Full reasoning in `docs/DESIGN.md` §9 —
     read it before re-litigating.
3. **Every number on screen must be computed from real data.** No hardcoded demo values, ever.
   If a value is estimated, the model carries `estimated=True` and the UI shows it.
4. **Every module must be runnable and testable in isolation** via a `make` target. If a change
   can only be verified by running the whole demo, the change is wrong.
5. **The demo must work with zero network access.** Replay from local files. The LLM call is the
   only network dependency and must degrade gracefully (see `agent/diagnose.py` fallback).
6. **Do not add features not listed in `docs/TASKS.md`.** If you think of one, append it to the
   Icebox section of TASKS.md and keep going. Scope creep is the #1 failure mode here.
7. **`src/copilot/models.py` is the data contract.** Change it deliberately and update all
   consumers + tests in the same commit. Never let two modules invent parallel shapes.
8. **No magic numbers outside `config.py`.** Every threshold, price, and window size is a named
   constant with a comment stating its unit and how it was chosen.

### Explicitly out of scope — do not build

User auth · multi-tenancy · billing · settings pages · LLM prompt/token tracing · model routing
between LLM providers · mobile responsive layout · dark-mode toggle · Kubernetes deployment ·
marketing site · anything in the "CUT" list of `docs/PRD.md`

---

## 3. Architecture in one paragraph

Telemetry (replayed public traces, or live DCGM from one real GPU node) flows through a single
normalizing ingest into **DuckDB**. A **detector pipeline** of cheap statistical checks runs on
each window and emits `Anomaly` objects. Each anomaly triggers the **diagnosis agent**, an LLM
tool-use loop whose tools *query DuckDB for more telemetry* — it forms a hypothesis, tests it
against data, and returns a `Diagnosis` with an evidence chain and a calibrated confidence. The
**cost model** converts degradation into $/minute. The **remediation generator** turns the
diagnosis into a concrete runbook. FastAPI streams all of it over WebSocket to a React console.
A separate **benchmark harness** replays labeled incidents and scores us against a threshold-alert
baseline.

Full detail: `docs/ARCHITECTURE.md`. Read it before touching `src/`.

---

## 4. Repo map

```
infra-copilot/
├── CLAUDE.md               ← you are here
├── Makefile                ← every workflow is a make target; use these, not raw commands
├── pyproject.toml
├── .env.example
├── docs/
│   ├── PRD.md              ← what we're building and why (read once)
│   ├── DATA_ANALYSIS.md    ← what the dataset actually contains. READ FIRST.
│   ├── VALIDATION.md       ← the measured core claim. Every threshold comes from here.
│   ├── FEATURES.md         ← every feature + measurable success criteria
│   ├── ARCHITECTURE.md     ← how it fits together (read before coding)
│   ├── API.md              ← the wire contract. Read before touching api/ or console/.
│   ├── TASKS.md            ← the ONLY source of truth for what to build next
│   ├── DESIGN.md           ← design system. Read before ANY frontend work.
│   ├── FRONTEND.md         ← console architecture, state, perf budget
│   ├── GLOSSARY.md         ← shared vocabulary + naming + units
│   ├── DECISIONS.md        ← why things are the way they are. Read before arguing.
│   ├── SETUP.md            ← environment, known failures
│   ├── DATA_SOURCES.md     ← dataset URLs, schemas, gotchas
│   └── DEMO_SCRIPT.md      ← the 5-minute demo, beat by beat
├── src/copilot/
│   ├── models.py           ← DATA CONTRACT. Read first, change carefully.
│   ├── config.py           ← all tunables
│   ├── store.py            ← DuckDB access layer
│   ├── replay/             ← dataset adapters + the replay clock
│   ├── detect/             ← statistical detectors (NO LLM HERE)
│   ├── agent/              ← LLM diagnosis loop + tools
│   ├── economics/          ← cost model
│   ├── remediate/          ← runbook generation
│   ├── bench/              ← benchmark harness vs. baseline
│   └── api/                ← FastAPI + WebSocket
├── tests/                  ← pytest; every module has one
├── console/                ← React + Vite operator console
├── data/                   ← gitignored. Traces land here.
└── scripts/                ← data fetch, demo runner
```

---

## 5. How to work in this repo

### Start of every session

1. Read `docs/TASKS.md`. Pick the highest `[ ]` task that is not blocked.
2. Read the matching feature in `docs/FEATURES.md` — it has the success criteria the task
   must satisfy. **A task is not done because code exists; it is done when its feature's
   criteria pass.**
3. Read `src/copilot/models.py` to refresh the data contract.
4. Run `make check` to confirm the repo is green *before* you change anything.

### Before writing anything that crosses the backend/frontend boundary

Read `docs/API.md`. Backend/console payload drift is the most expensive bug available in
this project, because both sides look correct in isolation.

### While working

- Write the test first when behavior is well-defined (detectors, cost model, adapters).
- Run `make test-fast` after every meaningful change. It must stay under 10 seconds.
- Use `make dev` to run API + console together.
- When you finish a task, tick it in `docs/TASKS.md` in the same change.

### Before saying you're done

Run `make check`. It runs lint, typecheck, and fast tests. If it is not green, you are not done.

### Commands

| Command | What it does |
|---|---|
| `make setup` | Install python + node deps, create data dirs |
| `make data` | Download/prepare trace datasets into `data/` |
| `make data-synthetic` | Generate synthetic traces only — no download, always works |
| `make test-fast` | Unit tests, no LLM, <10s |
| `make test` | Full suite incl. integration |
| `make check` | lint + typecheck + fast tests — **the gate** |
| `make dev` | API (:8000) + console (:5173) |
| `make replay SCENARIO=nic_degradation` | Headless scenario run, prints timeline |
| `make bench` | Benchmark harness → `bench/results/latest.json` |
| `make demo` | Exact demo sequence, deterministic seed |

---

## 6. Conventions

- **Python 3.11+**, type hints everywhere, **pydantic v2** for all data shapes.
- **Format/lint:** `ruff`. **Typecheck:** `mypy src/`.
- **Tests:** `pytest`. Any test that calls an LLM is marked `@pytest.mark.llm` and excluded from
  `test-fast`. Any test needing the full pipeline is `@pytest.mark.integration`.
- **Time:** everything UTC, epoch seconds (float). Replay uses a virtual clock — never call
  `time.time()` inside `src/copilot/` except in `replay/engine.py`.
- **Logging:** `structlog`, JSON to stdout. Always log `anomaly_id` / `diagnosis_id` so a single
  incident is followable end to end.
- **Errors:** no bare `except:`. Catch specific exceptions, log with context.
- **Frontend:** TypeScript, functional components, Tailwind v4, zustand. One route, no router.
  Colours and type come from `console/src/design/tokens.ts` and `index.css` — never hardcode
  a hex value in a component. `docs/DESIGN.md` is canonical.
- **Commits:** imperative subject, reference the TASKS.md id, e.g. `T-12: add straggler detector`.

---

## 7. Definition of done for the hackathon

Submittable when — and only when — all of these are true:

- [ ] `make demo` runs end to end, **offline**, under 5 minutes, deterministically
- [ ] `make bench` produces a table: detection rate + median time-to-detect vs. baseline
- [ ] `make check` is green
- [ ] Console shows in one screen: fleet health → anomaly → diagnosis + evidence → live $ meter → runbook
- [ ] Backup demo video recorded
- [ ] README explains setup in ≤5 commands

Everything else is optional. Re-read this list when tempted to add something.
