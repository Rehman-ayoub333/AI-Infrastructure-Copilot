# The recorded agent run

**Owns:** the provenance of `demo/recorded_run_job_1_worker_0.json`.
**Read this before putting the fixture on a slide.**

---

## 1. What it is

One real call to `claude-sonnet-5`, diagnosing `job_1` worker 0 — the silent
straggler the detector emits at t=600s. Real tool calls against real DuckDB
queries over the real trace, real evidence chain, real latency.

Reproduce it with:

```
python scripts/record_agent_run.py
```

## 2. Say on stage that it is recorded

**The deck must state plainly that the agent segment is a recorded run.** Not in
a footnote — in the narration.

Suggested line: *"The agent call is pre-recorded so the demo runs with no
network. Everything upstream of it — detection, timing, the benchmark — is live,
and you can re-run the agent yourself with one command."*

That sentence costs nothing and buys the room's trust. A recording presented as
live is a lie about the one thing this project is about, and it is the single
easiest thing for a judge to catch.

## 3. It was SELECTED, and here is the selection

Five live runs were made against the same anomaly on 2026-08-06, after the
`get_worker_baseline` correctness fix landed (`AI_AGENT_DESIGN.md` §11). The
recorded one is the fifth. It was chosen for the quality of its evidence chain,
not because the others failed to run.

| # | latency | tool calls | fault class | confidence |
|---|---|---|---|---|
| 1 | 51.2 s | 3 | `silent_straggler` | 0.55 |
| 2 | 75.4 s | 4 | `hardware_heterogeneity` | 0.40 |
| 3 | 65.1 s | 5 | `silent_straggler` | 0.55 |
| 4 | 58.2 s | 5 | `colocation_interference` | 0.45 |
| **5 — recorded** | **63.0 s** | **4** | **`silent_straggler`** | **0.55** |

**3 of 5 reached `silent_straggler`.** Runs 3 and 4 gathered *byte-identical*
evidence and reached different conclusions.

## 4. Why that is not hidden, and not fatal

Three things make the variance survivable, and all three are worth saying out
loud if asked:

1. **No measured claim depends on it.** The detector is pure statistics and never
   calls a model. `make bench` scores detector output only. Detection rate and
   time-to-detect — every number we compete on — are unchanged whichever way the
   agent lands. The agent explains after the fact.

2. **The dissents are defensible, not confused.** Run 2 argued that rank 0 was
   already elevated before t=600 and that ranks 0–2 cluster together, so this
   looks like a standing difference rather than an incident. That is a real
   reading of the data — `VALIDATION_REPORT.md` §6.4c independently records that
   worker 0's margin is minimal. The model is disagreeing with a marginal call,
   not hallucinating.

3. **Confidence tracks it.** Every run came in at 0.40–0.55. Nothing was
   confidently wrong. The calibration instruction is doing its job, and a
   well-calibrated 0.55 on a genuinely marginal case is the correct output.

## 5. What it does not excuse

Selecting a fixture is legitimate; **presenting it as typical is not.** If a
judge asks "does it always say that?", the answer is "no — three times in five,
and here is the table." Anything else forfeits the credibility that the rest of
this repo is built to earn.
