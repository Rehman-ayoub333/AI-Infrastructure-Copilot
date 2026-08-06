# PRD — AI Infrastructure Copilot

**Status:** locked for the hackathon. Changes require an explicit decision, not a drive-by edit.

---

## 1. Problem

Large GPU training jobs fail constantly, and the failures are mostly *silent* before they are
loud. A NIC degrades, a GPU thermally throttles, an NVLink develops correctable errors — none of
these trip a threshold alert. What they do is make one rank slightly slower than its peers. In a
synchronous collective, one slow rank slows every rank. The job looks healthy on every dashboard
while burning full cost at reduced throughput, until it eventually crashes or finishes late.

Documented reality:

- ~2 in 5 jobs fail before completing at production scale
- Meta's Llama 3.1: 419 interruptions in 54 days on 16k GPUs, ~1 per 3 hours
- A single undetected fault can cascade to ~48h of lost work via checkpoint restore
- Research consensus (ARGUS, GPUAlert, Minder, Mycroft, ByteRobust, C4): no existing system
  achieves fine granularity + always-on + real-time cross-rank analysis at 10k+ GPU scale

## 2. Why existing tools don't solve it

| Category | Example | Gap |
|---|---|---|
| Telemetry agents | NVIDIA DCGM, NVSM | Emit metrics. Do not diagnose. |
| Dashboards | Grafana + Prometheus | Assume a human already knows what to look at. |
| Schedulers | Run:ai, Determined, SkyPilot | Place work; don't do failure forensics. |
| Neocloud internals | Together, CoreWeave self-healing | Proprietary, non-portable, single-vendor. |
| Research | ARGUS, Minder, Mycroft, GPUAlert | Papers, not products. No usable open implementation. |

**The opening:** the best known methods live in academic papers and inside four hyperscalers.
There is no open, vendor-neutral product. We build one.

## 3. Users

**Primary:** on-call infrastructure engineer at an org running 100–10,000 GPUs. Wants to know
*which device to cordon* at 3am, not that "cluster health is degraded."

**Secondary:** GPU cloud provider (neocloud) operations team. Wants to detect and evict bad
hardware before customers notice. Shortest sales cycle — they have the pain, the budget, and
the fleet.

**Tertiary:** ML platform lead who owns the training budget and gets asked why the run cost 2×
the estimate.

## 4. What success looks like at the demo

A judge watches a training job that looks completely healthy — every dashboard green — and the
system says:

> *"Rank 247 is 4.1% slower than the cohort. This is NIC-level, not thermal — here is the
> evidence. You are burning $312/minute. Cordon node gpu-0031, restart from step 41,200
> excluding rack R4."*

…and the ground-truth label from the real trace confirms it.

That is the 20-second clip the entire project exists to produce.

## 5. Scope

### MUST — the MVP. Nothing ships without these.

| ID | Feature | Acceptance |
|---|---|---|
| M1 | Telemetry replay engine | Streams a public trace + synthetic scenarios through one normalized shape at configurable speed, deterministically under a fixed seed |
| M2 | Statistical detector pipeline | Straggler + thermal-drift + collective-latency detectors emit `Anomaly` with a score; runs on windows without any LLM call |
| M3 | Diagnosis agent | LLM tool-use loop that makes ≥2 telemetry queries before concluding; returns culprit, evidence chain, calibrated confidence; has an offline fallback |
| M4 | Cost model | Live $/min from GPU count × price × measured degradation factor; never hardcoded |
| M5 | Remediation runbook | Concrete, copy-pasteable steps referencing the actual culprit device and step number |
| M6 | Operator console | One screen: fleet health → anomaly → diagnosis + evidence → $ meter → runbook |
| M7 | Benchmark harness | Detection rate + median time-to-detect + false-positive rate, ours vs. threshold baseline, on labeled incidents |

### SHOULD — only after all MUSTs are green and polished

- Predictive warning (thermal drift → likely fault in N hours)
- Checkpoint-strategy optimizer (frequency vs. MTBF vs. restore cost)
- Fleet topology map with anomaly overlay
- Auto-written post-mortem document

### COULD — do not start before day 6

- Guarded closed-loop remediation against a live GPU node
- Dataloader / I-O starvation detection
- Multi-cluster federation

### CUT — do not build, at all

LLM prompt/token tracing · prompt versioning · token cost dashboards · chat-with-your-logs ·
model routing between LLM providers · user auth · multi-tenancy · billing · settings pages ·
mobile layout · dark-mode toggle · Kubernetes operator · marketing site

**Rationale for the CUT list:** every item on it is either (a) a crowded application-layer
feature that scores near zero on Originality with this judging panel, or (b) infrastructure
plumbing that consumes demo-building time and earns no points.

## 6. Non-goals

- We are not building a production monitoring platform. We are building a proof, plus a
  benchmark that makes the proof credible.
- We are not trying to beat DCGM at metric collection. We consume it.
- We are not claiming to run at 10k GPU scale. We claim the *method* works and show it on real
  traces at the scale we can obtain.

## 7. Risks

| Risk | Mitigation |
|---|---|
| Public trace schemas are messier than expected | Timebox schema work to 4h; synthetic generator is the fallback and ships first |
| Live demo fails | Record backup video by day 6; demo runs from local replay, never live network |
| Agent's diagnosis is wrong on stage | Show calibrated confidence + evidence, never a bare verdict. "78%, here's why" survives being wrong. |
| Read as "just monitoring" | Lead with the *action* — runbook and execute path — not the observation |
| Scope creep | Feature list frozen end of day 2. Everything after is polish. |

## 8. Open questions

- [ ] Which sponsor tracks are announced? Keep the compute/storage layer swappable until then.
- [ ] Confirm the labeled-incident set is usable as ground truth — **this is the go/no-go gate**
- [ ] Do we rent one real GPU node for a live segment, or replay only?
