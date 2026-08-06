# AI Infrastructure Copilot

**An autonomous SRE agent for GPU training fleets.**

Two out of five large training jobs fail before they finish. Meta's Llama 3.1 run hit 419
unexpected interruptions in 54 days — roughly one every three hours. A single undetected GPU
fault can cascade into ~48 hours of lost work through checkpoint restore.

Today's tooling emits metrics. It does not diagnose. This does.

It watches cluster telemetry, catches silent degradation that threshold alerting misses,
root-causes it to a specific node/rank/device with an evidence chain, quantifies the dollars
burning per minute, and emits an executable remediation runbook.

---

## Quickstart

```bash
git clone <this repo> && cd infra-copilot
make setup                 # python venv + node deps
cp .env.example .env       # add ANTHROPIC_API_KEY (optional -- see below)
make data-synthetic        # generate traces, no download needed
make check                 # lint + typecheck + tests. should be green.
make demo                  # the full demo, offline, deterministic
```

Then `make dev` and open http://localhost:5173.

**Windows:** the Makefile needs a POSIX shell. Use WSL2 or Git Bash. Everything else is
cross-platform.

**No API key?** Set `COPILOT_AGENT_ENABLED=false`. The diagnosis agent falls back to a
deterministic rule-based explainer, and the entire demo still runs end to end.

---

## How it works

```
  traces / live DCGM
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
   ┌─────────────┐
   │  detectors  │  statistical only -- NO LLM. cheap, fast, explainable.
   └──────┬──────┘
         Anomaly
          ▼
   ┌─────────────┐
   │  diagnosis  │  LLM tool-use loop. Its tools QUERY DuckDB for more
   │    agent    │  telemetry -- hypothesize, test, conclude.
   └──────┬──────┘
        Diagnosis (culprit + evidence chain + calibrated confidence)
          ▼
   ┌──────────────┬──────────────┐
   │ cost model   │  remediation │
   │  $ / minute  │   runbook    │
   └──────┬───────┴──────┬───────┘
          ▼              ▼
        FastAPI + WebSocket → React operator console
```

**The key architectural decision:** the LLM is not in the hot path. Anomaly detection is
statistical, so it runs continuously at negligible cost. The LLM is invoked only once a detector
fires, where its actual strength — correlating heterogeneous signals into a causal story — is
worth paying for.

---

## The benchmark

The point of this project is not that it produces plausible-sounding explanations. It is that
the explanations are *measurably* faster and more accurate than what teams use today.

```bash
make bench
```

Replays labeled incidents from public cluster traces and scores the agent against a
threshold-alerting baseline on detection rate, median time-to-detect, and false-positive rate.
Results land in `bench/results/latest.json`.

See `docs/DATA_SOURCES.md` for the datasets and their ground-truth labels.

---

## Repo layout

| Path | What's in it |
|---|---|
| `CLAUDE.md` | **Start here.** Rules, conventions, and workflow. |
| `docs/PRD.md` | What we're building and, more importantly, what we're not |
| `docs/ARCHITECTURE.md` | Module-by-module design and the data contract |
| `docs/TASKS.md` | The build order. Single source of truth for what's next. |
| `docs/DATA_SOURCES.md` | Dataset URLs, schemas, known gotchas |
| `docs/DEMO_SCRIPT.md` | The 5-minute demo, beat by beat |
| `src/copilot/` | The engine |
| `console/` | React operator console |
| `tests/` | pytest |

Run `make help` for every available command.

---

## Status

Pre-alpha, built for the AI Infra Summit Hackathon (Sept 2026).
