# AI Infrastructure Copilot

**An autonomous SRE agent for GPU training fleets.**

It finds the failures your thresholds cannot see.

In a real Alibaba training job, one worker spikes to 2.35× its normal iteration time for seventy
seconds — any monitoring tool catches that. A different worker in the same job runs ~10% slow
for forty minutes while **every value it reports stays inside the range its healthy peers also
visit**. No static threshold isolates it, and we can show you the arithmetic.

This finds it, names it, prices it in GPU-hours, and emits a runbook — and stays silent on the
worker in the control job that has simply always been slow.

---

## Quickstart — five commands, verified on a clean clone

```bash
git clone --depth 1 https://github.com/alibaba/clusterdata.git clusterdata   # 1. the dataset
git clone <this repo> infra-copilot && cd infra-copilot                      # 2.
bash scripts/setup.sh                                                        # 3. venv + deps
cp .env.example .env                                                         # 4. optional
.venv/bin/python -m copilot.demo --assert-offline                            # 5. the demo
```

On Windows the last line is `.venv/Scripts/python.exe -m copilot.demo --assert-offline`.
If you have `make`, steps 3 and 5 are `make setup` and `make demo` — same code, same result.

The demo takes **~105 seconds**, runs **entirely offline** (`--assert-offline` seals the socket
layer and fails loudly if anything reaches for the wire), and is **byte-identical on every run**.
Verify that last claim yourself:

```bash
bash scripts/check_determinism.sh    # three runs, diffed
```

**No API key needed.** The agent segment replays a pre-recorded *real* model run — real tool
calls against this trace, real evidence chain, documented in `demo/RECORDED_RUN.md`. Pass
`--live` to make the call yourself.

Then `make dev` and open <http://localhost:5173> for the operator console.

> **These five commands were run against a real clean clone on 2026-08-12**, on Windows with no
> `make` installed, into an empty directory with a fresh virtualenv. Setup, the demo, the
> benchmark and the 316-test gate all passed, and the clean clone produced the **same run digest
> `af18e7343b583aa5`** as the development checkout. If a step here does not work for you, that is
> a bug in this README and not in your machine.

---

## What it does, in the order it does it

```text
  Alibaba cluster trace (replayed from local CSV, virtual clock)
          │
          ▼
   ┌─────────────┐
   │   ingest    │  normalize everything to one TelemetrySample shape
   └──────┬──────┘
          ▼
      ┌───────┐
      │DuckDB │  columnar store, windowed queries
      └───┬───┘
          ▼
   ┌─────────────┐   median/MAD across the cohort, per 120s window.
   │  detectors  │   NO LLM HERE. Cheap enough to run forever.
   └──────┬──────┘   Fires on CHANGE-from-own-baseline, sustained.
         Anomaly
          ▼
   ┌─────────────┐
   │  diagnosis  │  LLM tool-use loop. Its tools QUERY DuckDB for more
   │    agent    │  telemetry — hypothesize, test, discard, conclude.
   └──────┬──────┘
        Diagnosis (culprit + evidence chain + calibrated confidence)
          ▼
   ┌──────────────┬──────────────┐
   │ cost model   │  remediation │
   │  GPU-hours   │   runbook    │
   └──────┬───────┴──────┬───────┘
          ▼              ▼
        FastAPI + WebSocket → React operator console
```

**The load-bearing decision: the LLM is not in the hot path.** Detection is statistical, so it
runs continuously at negligible cost and its verdicts are reproducible. The model is invoked
only *after* a detector fires, on the question it is actually good at — *why* — and it answers by
calling tools that query the trace.

**The second one: we detect change, not level.** A worker that has always been 8.5% slower than
its cohort is not an incident; it is a different data shard or an older GPU, and paging someone
about it is how monitoring loses its audience. Every threshold rule fires on that worker. We do
not.

---

## The benchmark

The claim is not that the explanations sound plausible. It is that the detections are
*measurably* different from what a threshold gives you.

```bash
make bench          # or: .venv/bin/python -m copilot.bench.harness --out bench/results/latest.json
make metrics        # regenerate the slide in demo/slides/, verbatim
```

Against a threshold baseline swept 400–900 and **reported at its own optimum**, plus a per-job
oracle tuned with hindsight nobody has in production:

| | Threshold (per-job BEST) | Copilot |
|---|---|---|
| False positives on the control job | **46** | **0** |
| Isolates the silent straggler? | **No — even with hindsight** | Yes |
| Median time-to-detect, silent class | 6 s | 360 s |

**The baseline is faster, and it does not matter.** It fires on a single sample, which is
precisely the property that produces those 46 false alarms on a clean job. We require three
consecutive two-minute windows: it costs six minutes and buys zero false positives. The
comparison that matters is not fast versus slow — the baseline **never detects the silent case,
at any threshold**. Detection versus no detection.

**Read the honesty block printed under the table.** Our silent-class detection rate is ~100%
*by construction*, because the labels were derived by the algorithm being scored. That number is
not the evidence; the control column and the authors' own README agreeing with our labels on 4
of 4 jobs are.

---

## What this does not claim

- **No thermal, ECC, NVLink, PCIe or collective-latency diagnosis.** The trace has no such
  columns. Removing those fault classes was a credibility gain, not a loss.
- **No dollar figures.** Waste is measured in GPU-hours, which come straight from the trace.
  Dollars need a price per GPU-hour, and no source for this hardware is cited anywhere in this
  project. Set `COPILOT_USD_PER_GPU_HOUR` *and* `COPILOT_USD_PER_GPU_HOUR_SOURCE` if you have
  one; the config refuses a price without a source.
- **No causal claim across substrates.** The per-second telemetry and the cluster-wide trace
  share no join key. Attribution is *plausible cause from the same cluster*, labelled as such in
  the UI and structurally enforced — the Substrate B tools cannot accept a worker rank.
- **The demo hero is a marginal detection, and we say so first.** Worker 0 clears the trigger by
  0.66 percentage points and holds for exactly the three windows required. That is the honest
  picture and it is the point: the interesting stragglers are marginal. The obvious ones you
  already catch.

---

## Commands

| Command | What it does |
|---|---|
| `bash scripts/setup.sh` | venv, deps, data dirs, dataset check |
| `make demo` | the demo sequence, offline, deterministic, ~105 s |
| `make demo-offline` | the same with the socket layer sealed |
| `make demo-determinism` | three runs, diffed — the determinism claim |
| `make bench` | benchmark vs. the threshold baseline |
| `make metrics` | regenerate the metrics slide, verbatim |
| `make check` | lint + typecheck + fast tests — **the gate** |
| `make replay JOB=job_2` | headless timeline for one job |
| `make preflight` | the morning-of checklist |
| `make dev` | API (:8000) + console (:5173) |
| `make attribution` | build Substrate B (optional, a few minutes) |

Everything is also runnable without `make` — every target is one `python -m` or one
`bash scripts/…` invocation. Run `make help` for the full list.

---

## Repo layout

| Path | What's in it |
|---|---|
| `CLAUDE.md` | **Start here.** Rules, conventions, workflow. |
| `docs/README.md` | Index of the docs, and which one owns which decision |
| `docs/VALIDATION_REPORT.md` | The measured core claim. Every threshold comes from here. |
| `docs/DECISIONS.md` | Why things are the way they are. Read before arguing. |
| `docs/DEMO_PLAN.md` | The 3-minute demo, beat by beat |
| `demo/DECK.md` | The six slides, and the provenance of every number on them |
| `demo/RECORDED_RUN.md` | Provenance of the pre-recorded agent run |
| `src/copilot/` | The engine |
| `console/` | React operator console |
| `tests/` | pytest — 316 fast tests |

---

## Status

Built for the AI Infra Summit Hackathon (Sept 2026). Detection, benchmark, agent, cost, runbook,
API and console are complete; `make check` is green. Known limitations are recorded in
`docs/VALIDATION_REPORT.md` §8 and `HANDOVER.md` rather than omitted.
