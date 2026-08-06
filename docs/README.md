# Documentation index

**Read this first.** It says which document owns which decision, so that when two documents seem
to disagree you know which one wins.

---

## Ownership map

| Question | Document | Status |
|---|---|---|
| What are the rules for working here? | `../CLAUDE.md` | canonical |
| What does the dataset actually contain? | `DATA_ANALYSIS.md` | canonical |
| **Is the core claim true?** | **`VALIDATION_REPORT.md`** | **canonical — supersedes `VALIDATION.md`** |
| Why is anything the way it is? | `DECISIONS.md` | canonical |
| What are we building, and what is out? | `PRD.md` | canonical |
| What must each feature do? | `FEATURES.md` | canonical |
| How do the pieces fit? | `SYSTEM_DESIGN.md` | canonical |
| What does each module do exactly? | `MODULE_SPECIFICATIONS.md` | canonical |
| How does data move and change units? | `DATA_FLOW.md` | canonical |
| How does the agent work? | `AI_AGENT_DESIGN.md` | canonical |
| How does the backend work? | `BACKEND_DESIGN.md` | canonical |
| How does the console work? | `FRONTEND_DESIGN.md` | canonical — supersedes `FRONTEND.md` |
| What does it look like? | `DESIGN.md` | canonical |
| What is the wire format? | `API.md` | canonical |
| How do we prove it works? | `BENCHMARK_DESIGN.md` | canonical |
| What could go wrong? | `RISK_ANALYSIS.md` | canonical |
| What do we build, in what order? | `IMPLEMENTATION_ROADMAP.md` | canonical — supersedes `TASKS.md` |
| What do we say on stage? | `DEMO_PLAN.md` (3 min) | canonical — `DEMO_SCRIPT.md` is the 5-min cut |
| Where is the data, and what are the traps? | `DATA_SOURCES.md` | canonical |
| What does this word mean? | `GLOSSARY.md` | canonical |
| How do I set up? | `SETUP.md` | canonical |

### Superseded — do not follow

### Documents

| File | Superseded by | Why |
|---|---|---|
| `VALIDATION.md` | `VALIDATION_REPORT.md` | proposed an absolute-threshold rule that **failed** V-02 |
| `FRONTEND.md` | `FRONTEND_DESIGN.md` | pre-dates the 10-worker cohort and `BaselinePanel` |
| `TASKS.md` | `IMPLEMENTATION_ROADMAP.md` | pre-dates the dual-substrate design |
| `ARCHITECTURE.md` | `SYSTEM_DESIGN.md` + `MODULE_SPECIFICATIONS.md` | retained for the data-flow diagram only |
| `DEMO_SCRIPT.md` | `DEMO_PLAN.md` | 5-min cut; the event is 3 min |

### Source files — tombstoned, safe to delete once no imports remain

| File | Replaced by | Why |
|---|---|---|
| `detect/straggler.py` | `divergence.py` + `persistence.py` | split: measurement vs decision (D-22) |
| `detect/thermal.py` | — | no temperature column exists |
| `detect/collective.py` | — | no collective-latency column exists |
| `replay/scenarios.py` | `adapters/minibatch.py` | synthetic scenarios cut; real data carries the demo |
| `replay/fetch.py` | — | dataset is local; nothing to download |
| `replay/adapters/alibaba.py` | `minibatch.py` + `pai.py` | two substrates, no join key |
| `replay/adapters/philly.py` | — | fallback dataset unnecessary |
| `components/FleetGrid.tsx` | `CohortGrid.tsx` | it is a cohort of workers, not a fleet |
| `components/NodeCell.tsx` | `WorkerCell.tsx` | workers (ranks), not machines |
| `components/ScenarioPicker.tsx` | `JobPicker.tsx` | real jobs, not scenarios |
| `tests/test_detect.py` | `test_divergence.py` + `test_persistence.py` | mirrors the detector split |

**Every tombstoned file contains a comment naming its replacement.** Read the tombstone before
recreating anything — each one records a decision that was made for a measured reason.

**When two documents conflict, the canonical one wins. If the canonical one is wrong, fix it —
do not work around it.**

---

## Reading order

**Before writing any code**
1. `../CLAUDE.md` — rules
2. `VALIDATION_REPORT.md` — what is proven and what is not
3. `SYSTEM_DESIGN.md` — the dual-substrate decision
4. `IMPLEMENTATION_ROADMAP.md` — what to build first

**Before touching a module** → `MODULE_SPECIFICATIONS.md` for that module.
**Before touching the agent** → `AI_AGENT_DESIGN.md`.
**Before touching the console** → `FRONTEND_DESIGN.md`, then `DESIGN.md`.
**Before crossing the backend/frontend boundary** → `API.md`.

---

## The five facts that drive every design decision

1. **The main PAI trace has no time-series telemetry.** `sensor` and `machine_metric` are
   per-instance lifetime aggregates. Hence the dual-substrate architecture.
2. **The dataset has no thermal, ECC, NVLink, PCIe, or collective-latency columns.** We do not
   diagnose those faults. Removing them was a credibility gain, not a loss.
3. **The demo hero is job_1 worker 0, not worker 6.** The dataset README points at worker 6,
   whose anomaly is loud and threshold-catchable. Following it would have demoed the baseline's
   win.
4. **Persistence *and* delta-from-own-baseline are both required.** Magnitude alone ranks a
   healthy transient first. Absolute level alone fires on the negative control. Measured, twice.
5. **Substrate A and Substrate B share no join key.** Attribution context is *plausible cause
   from the same cluster*, never *the cause of this worker's problem*. Four enforcement layers.

**Any change that contradicts one of these five needs new measurement, not a new argument.**

---

## Current state

| | |
|---|---|
| Phase | Planning complete; **Phase 0 validation incomplete** |
| Blocking | V-01…V-06 need a working shell (`RISK_ANALYSIS.md` R-08) |
| Human decisions open | B-01 lablab rules · B-03 team · B-07 GPU price |
| Next action | run `python scripts/validate_phase0.py --data ../clusterdata` |
| Code written | **none** — by design, awaiting "Begin coding with Claude Code" |
