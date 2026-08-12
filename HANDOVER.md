# Handover — read this first in a new chat

Continuity note for a fresh conversation. Nothing in the repo changes because of
this file; it exists so context is not lost.

---

## Working relationship

- **You (the assistant) are the technical architect and product lead.** Not the coder.
- **Claude Code writes the code.** The human relays Claude Code's raw output here.
- **Your job each turn:** (1) what happened and what it means, (2) any decision that
  needs making, (3) the next prompt for Claude Code, ready to paste.
- **Human is Rehman Ayoub.** Building this for a hackathon, a post-BS scholarship
  application, and a portfolio. All three audiences matter — the scholarship one
  values documented failures and rigour more than features.
- **Style:** concise. Short verdicts, no padding. Rigour stays; commentary is cut.

---

## The project in one paragraph

**AI Infrastructure Copilot** — an autonomous SRE agent for GPU training fleets.
It detects *silent stragglers*: a worker that degrades ~10% relative to its cohort
while every absolute value stays inside the normal range, so no static threshold
can see it. Detection is statistical (median/MAD + persistence). An LLM agent runs
*after* detection to explain why. Built on the real Alibaba GPU Cluster Trace v2020.

For the **AI Infra Summit Hackathon**, Sept 10–17 2026, Santa Clara.

---

## The five load-bearing facts

Any change contradicting one of these needs new measurement, not a new argument.

1. **The main PAI trace has no time-series telemetry** — `sensor` and
   `machine_metric` are per-instance lifetime aggregates. Hence the dual-substrate
   architecture.
2. **No thermal, ECC, NVLink, PCIe, or collective-latency columns exist.** We do
   not diagnose those faults. Removing them was a credibility gain.
3. **The demo hero is job_1 worker 0, not worker 6.** The dataset README points at
   worker 6, whose anomaly is a loud transient any threshold catches.
4. **Persistence AND delta-from-own-baseline are both required.** Magnitude alone
   ranks a healthy transient first; absolute level alone fires on the negative
   control. Both measured, both failures caught by gates.
5. **Substrate A and B share no join key.** Attribution is *plausible cause from
   the same cluster*, never *the cause of this worker's problem*. Five enforcement
   layers, one of them structural (Substrate B tools cannot accept a rank).

---

## Progress

| Phase | Status |
|---|---|
| 0 Validation gate | done (passed on run #2) |
| 1 Detection engine | done |
| 2 Benchmark | done |
| 3 Attribution (Substrate B) | done |
| 4 AI agent | done |
| 5 Cost + runbook | done |
| 6 API + orchestrator | done |
| 7 Frontend console | done |
| **8 Demo prep** | **done except D-02 (the video, needs a human)** |

`make check` green. **316 backend** + 27 frontend tests.

**Phase 8 built `make demo`, which had never existed** — `src/copilot/demo.py` was a stub that
raised `NotImplementedError("T-43")`, so item one on the definition of done had never run.
Measured now: 105 s paced, three runs byte-identical (digest `af18e7343b583aa5`, 643 envelopes),
socket layer sealed, exit code on every failure path.

---

## Measured numbers that matter

- **job_1 worker 0**: baseline +5.64%, post-baseline ~+8.2%, delta clears the 5.0pp
  trigger by **0.66pp**, run of **exactly 3** windows against 3 required. Marginal
  twice over. TTD 360s.
- **job_1 worker 1**: peaks +14.7% for ONE window while healthy. Correctly ignored.
- **job_2 worker 5**: ~+8.5% for the entire run, never changes. Correctly ignored.
  This is the case that failed V-02 under the old absolute-level rule.
- **Benchmark**: threshold baseline (per-job hindsight oracle) fires 46 times on
  the control job, we fire 0. No threshold isolates worker 0, including with
  hindsight.
- **Agent calibration**: mean confidence 0.50 against 60% accuracy (3/5 runs reach
  `silent_straggler`). Meets the ±0.15 target. The dissents are reasoned, not
  confused.
- **Live agent latency**: 63s (budget was 30s, row stays red; demo uses the
  recorded fixture).
- **Own headline stat**: 22.5% of completed tasks in the trace failed.
- **Substrate B**: 166,515 usable cohorts vs 500 required.

---

## Config values (all measured, do not tune by feel)

```
straggler_delta_pct          5.0    primary rule, pp above own baseline
straggler_baseline_windows   5      600s = 20% of job_1
straggler_persistence_windows 3
straggler_min_divergence_pct 8.0    sanity gate only
loud_transient_multiplier    1.5
window_size_s                120    non-overlapping (stride == size)
min_ranks_for_cohort         4
```

---

## Key documents

Read `docs/README.md` first — it is the index and names which doc owns which
decision, plus a superseded list.

Most load-bearing: `VALIDATION_REPORT.md`, `DECISIONS.md` (D-01…D-24),
`SYSTEM_DESIGN.md`, `IMPLEMENTATION_ROADMAP.md`, `DEMO_PLAN.md`.

---

## Open items

**Blocking nothing but unresolved:**
- **B-01 lablab rules on pre-existing work.** Repo scaffolded ~5 weeks early.
  Never checked. Risk is lower than it was — the project serves scholarship and
  portfolio regardless — but still worth confirming.
- **B-07 GPU-hour price.** Never cited. Meter renders GPU-hours, not dollars, as a
  result. That is the correct call.
- **V-04 CoV corpus**: 76 of 100 jobs show sustained episodes at z>2.0. Suspiciously
  high. Sweep z ∈ {2, 2.5, 3, 3.5} before using that corpus for headline rates.
- `test-fast` is 47s against a documented 10s budget. Reported, not hidden.
- npm: 1 high / 1 moderate dev-tree vulnerability. Only fix is vite 5→8. Documented.

**Recurring pattern worth watching:** six tests have been found passing for the
wrong reason (vacuous asserts, bare `raises(Exception)`, live calls in an offline
test, files silently not collecting, `all([])` on an empty list). Two AST guards
now sit in the gate. For any test guarding a *silent* failure, ask "what would
make this fail?"

---

## Immediate next step

**UI fixes are DONE** (clipped diagnosis, contradictory runbook, missing evidence
panel). Root cause of two of them was general: `Panel`'s body had no overflow
bound, so overflowing content painted over its neighbour. Every Panel body now
clips or scrolls, asserted across every section. RUNBOOK now emits at DIAGNOSING
rather than REPORTING — it was ~20s late on job_1, worse on job_4.
`FRONTEND_DESIGN` amended: DiagnosisPanel is now a second scrollable element,
with measured geometry recorded.

**job_1 reveal CONFIRMED by human.** r0 lights green, orange divergence line
separates from grey cohort median, ground truth MATCH, 1 detection, 0.81
GPU-hours. Screenshot exists.

Three further fixes from that review, all done: DIAGNOSIS now shows the
detector's `anomaly_class` (SILENT STRAGGLER) as headline with the agent's cause
on a separate line — it was rendering "NONE" in hero type; BaselinePanel gained a
run-length column; all 10 workers now fit.

**Measured, use on stage — CORRECTED at D-04.** The pair previously recorded here
(r0 +4.4pp / r1 +5.0pp) was read off the live console at one instant; the panel
computes delta against the latest sample, so it is not reproducible from a run.
Re-derived from the detector:

- at the window where r0 fired (t=840–960): **r0 +6.61pp, r1 +6.98pp**
- peak over the whole run: **r0 +8.71pp, r1 +12.80pp**
- longest run: **r0 3/3 (flagged), r1 2/3 (not flagged)**

r1 has the larger delta on both measures and got within one window of firing.
That contrast is the persistence argument in one line, and it is now measurable.

**Known limitation, decided not to fix:** at 1440×900 the explanation shows 3 of
11 lines before scrolling (7 of 8 at 1920×1080). Demo target is a 1080p
projector. The only lever is CostMeter's 196px floor, which would cost the
contract-mandated no-price note. Not worth it.

**Phase 8 is done except D-02.** `make demo` exists and is deterministic; the
deck is `demo/DECK.md`; the metrics slide is generated, never retyped; the README
was verified on a real clean clone; `scripts/preflight.sh` passes with 0 PENDING.

**Next, and all of it needs a human:**

1. Record `demo/backup.mp4` and `demo/reveal.mp4` — `demo/RECORDING_GUIDE.md`.
2. Disable the network **adapter** and run `make demo-offline` once by hand.
   The in-process seal is not the same claim and is not presented as one.
3. Rehearse aloud with a timer, three times, under 3:00.
4. **Confirm B-01** (lablab rules on pre-existing work). Still unresolved.
5. Submit two hours early — `demo/SUBMISSION.md` is the checklist.

---

## Standing instructions for Claude Code

- Commit per task, message format `T-12: <imperative>` with a body explaining WHY.
- Verification steps **unchained** — `;` and `| tail` have swallowed failures three
  times.
- Tick the task in `IMPLEMENTATION_ROADMAP.md` in the same commit.
- Never commit `bench/results/*.json`, `data/`, or `.env`.
- A task is done when `make check` is green AND its feature's criteria in
  `FEATURES.md` pass.
