# Kickoff prompt for Claude Code

Paste the block below into Claude Code from the repo root.

**Do not paste it until Phase 0 passes** — see the gate at the top of the prompt.

---

```
Read docs/README.md first. It is the index and it tells you which document owns
which decision.

Then read, in this order:
  1. CLAUDE.md                    the working rules
  2. docs/VALIDATION_REPORT.md    what is proven, and what failed
  3. docs/SYSTEM_DESIGN.md        the dual-substrate architecture
  4. docs/MODULE_SPECIFICATIONS.md  module contracts (M-01..M-12)
  5. docs/IMPLEMENTATION_ROADMAP.md what to build, in order

GATE — do this before writing any implementation code:

  Run:  python scripts/validate_phase0.py --data ../clusterdata --out bench/results/phase0.json

  If it exits non-zero, STOP and report which assertion failed. Do not
  work around a failed assertion. The three critical ones are:
    - job_1 worker 0 sustains >=6% divergence after t=1000
    - job_2 (negative control) produces ZERO detections under the corrected rule
    - no static threshold in 400-900 isolates worker 0

  If it passes, update docs/VALIDATION_REPORT.md section 6 with the real
  numbers, replacing every [UNVERIFIED] marker. Then continue.

THEN implement Phase 1 only: tasks T-01 through T-11 in
docs/IMPLEMENTATION_ROADMAP.md.

Stop when `make replay JOB=job_1` prints a correct timeline. That is
Milestone A. Do not start Phase 2 without checking in.

NON-NEGOTIABLE RULES (from CLAUDE.md — violating these means redoing work):

  1. Every number must trace to a measured source. If you cannot cite where a
     threshold came from, do not add it.
  2. The LLM never detects anomalies. Detection is median/MAD plus persistence.
     The LLM only explains, after a detector fires.
  3. Use median and MAD, never mean and standard deviation. With one bad worker
     in ten, the mean is dragged by the outlier being measured.
  4. Detect change from each worker's OWN baseline, not absolute level.
     Absolute level flags job_2 worker 5 on the negative control. This is the
     correction that came out of V-02 — see DECISIONS.md D-22.
  5. Do not build detectors for temperature, ECC, NVLink, PCIe, or collective
     latency. Those columns do not exist in this dataset.
  6. src/copilot/models.py is the data contract. Change it deliberately and
     update all consumers plus tests in the same commit.
  7. No magic numbers outside config.py.
  8. A task is done when `make check` is green AND its feature's success
     criteria in docs/FEATURES.md pass.

THE FOUR ACCEPTANCE CASES for detect/persistence.py (T-08). These define the
project. If any fails, stop and fix before proceeding:

  job_1 worker 0  -> SILENT straggler, onset between t=500 and t=1100
  job_1 worker 6  -> LOUD transient, around t=1800-1950
  job_1 worker 1  -> NOTHING (its +14.7% spike is one window; persistence kills it)
  job_2 (all)     -> ZERO anomalies for the entire run, including worker 5
                     which sits at +8-9% for the whole job but never changes

Several files are tombstones — they contain only a comment naming their
replacement. Read the tombstone before recreating anything; each records a
decision made for a measured reason. The list is in docs/README.md.

Work through the roadmap tasks in order. Tick each one in
docs/IMPLEMENTATION_ROADMAP.md in the same change that completes it.
```

---

## Before you paste this

| Check | Status |
|---|---|
| Phase 0 validation passed | ☐ **blocked — no working shell** |
| lablab rules on pre-existing work confirmed (B-01) | ☐ |
| Team formed (B-03) | ☐ |
| Citable GPU-hour price (B-07) | ☐ |

**The first row is the real gate.** The other three can run in parallel with Phase 1.

## Follow-up prompts

Once Milestone A lands, continue with one phase at a time. Checking in between
phases is deliberate — it is where scope decisions get made while they are still
cheap.

| After | Prompt |
|---|---|
| Milestone A | `Implement Phase 2 (T-12..T-16) from docs/IMPLEMENTATION_ROADMAP.md. Read docs/BENCHMARK_DESIGN.md first. Stop when make bench produces the comparison table.` |
| Milestone B | `Implement Phase 4 (T-22..T-26). Read docs/AI_AGENT_DESIGN.md first — especially section 6, the safety constraints. Stop when the agent produces a Diagnosis with a populated evidence chain.` |
| Milestone C | `Implement Phase 6 (T-30..T-33). Read docs/BACKEND_DESIGN.md and docs/API.md first. The GROUND_TRUTH-after-DIAGNOSIS ordering is asserted in tests — do not break it.` |
| API done | `Implement Phase 7 (F-01..F-11). Read docs/FRONTEND_DESIGN.md then docs/DESIGN.md. Make it correct in grey before you make it beautiful.` |

**Phase 3 (attribution) is deliberately absent from that sequence.** It is gated
on V-05 showing at least 500 usable cohorts. Decide after Phase 0 whether it is
in scope at all — see RISK_ANALYSIS.md R-01.
