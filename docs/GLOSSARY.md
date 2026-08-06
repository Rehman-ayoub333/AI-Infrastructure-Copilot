# Glossary

Shared vocabulary. Half of all merge conflicts in a fast build are two people naming the
same thing differently. Use these words, in code and on stage.

---

## Domain

**Rank** — one process in a distributed training job, typically one GPU. Ranks in a
synchronous collective advance in lockstep, which is why one slow rank slows all of them.
That property is the entire product.

**Cohort** — all ranks in a job excluding the one under suspicion. Statistics are always
computed against the cohort, never against a global average.

**Straggler** — a rank running measurably slower than its cohort. May be silent (nothing
crosses a threshold) or loud (obvious failure). We care about the silent ones.

**Silent degradation** — a fault that reduces throughput without tripping any absolute
threshold. The gap between "statistically detectable" and "threshold-visible" is the
product.

**Collective** — a synchronised communication operation across ranks (allreduce, allgather).
Its latency exposes network problems that per-device metrics miss.

**Onset** — when a fault actually began. Distinct from detection. `time_to_detect =
detected_ts − onset_ts`. Getting onset right is the difference between a benchmark and a
claim.

**Time-to-detect (TTD)** — the headline benchmark metric. Always seconds, always measured
from onset.

**Culprit** — the specific node/device/rank responsible. Naming the culprit — not merely
noticing a problem — is what separates us from threshold alerting.

**Blast radius** — how much of the job a fault degrades. In a synchronous collective a
single-rank fault has full-job blast radius. This is why the cost figure is large and why
it is honest.

**Cordon** — mark a node so the scheduler stops placing new work on it. Usually the first
remediation step: low risk, reversible, immediately useful.

**Checkpoint** — periodic saved state. Determines how much work is lost on failure, and it
is what `projected_waste_usd` is projected against.

---

## System

**Sample** — one metric reading from one device at one instant. `TelemetrySample`. The atom.

**Window** — a time slice of samples handed to detectors. Detectors never touch the store
directly.

**Detector** — a statistical check emitting `Anomaly`. **Never contains an LLM call.**

**Anomaly** — "something is off here, with this magnitude." Deliberately does *not* claim a
cause.

**Diagnosis** — the agent's causal conclusion: culprit, fault class, confidence, evidence.

**Evidence** — one step in the agent's reasoning: tool, query, finding, and whether it
supported or contradicted the working hypothesis. A demo asset, not a debug artifact.

**Fault class** — controlled vocabulary of eight causes. See `models.py::FaultClass`.

**Runbook** — the ordered remediation steps. The *action*.

**Replay** — streaming recorded or synthetic telemetry through the pipeline as if live.

**Scenario** — a replayable situation: telemetry plus ground truth.

**Ground truth / incident label** — what actually happened, from a dataset annotation or
synthetic injection. Everything in the benchmark is scored against it.

**Baseline** — static-threshold alerting. What teams run today. Implemented **fairly**.

**Act** — one of six console states (0 nominal … 5 confirmation). Derived, never set.

---

## Naming conventions

| Thing | Convention | Example |
|---|---|---|
| Node | `gpu-NNNN`, zero-padded 4 | `gpu-0031` |
| Device | `gpu-N` within a node | `gpu-3` |
| Job | `job-NNN` | `job-001` |
| Rank | integer, zero-based | `47` |
| Anomaly ID | `{detector}-{job}-{ts}-{suspect}` | `straggler-job-001-1757000510-rank47` |
| Metric | snake_case with unit suffix | `iteration_time_ms` |
| Fault class | snake_case | `nic_degradation` |
| Feature ID | `FT-nn` | `FT-05` |
| Backend task | `T-nn` | `T-11` |
| Frontend task | `F-nn` | `F-13` |

## Units — never ambiguous

| Quantity | Unit | Notes |
|---|---|---|
| Timestamps | epoch seconds, float, UTC | **Never** naive datetimes, never ms |
| Durations | seconds in models, ms in metric names | `time_to_detect_s`, `iteration_time_ms` |
| Money | USD, float | Never cents |
| Percentages | fraction 0–1 in models, ×100 only at render | `degradation_factor: 0.041` → "4.1%" |
| Confidence | fraction 0–1 | Rendered 0dp, **never rounded up** |
| Temperature | Celsius | |
| Throughput | Gbps | |

---

## Words we avoid

| Don't say | Say | Why |
|---|---|---|
| "AI-powered" | "agentic" or nothing | Says nothing to this audience |
| "monitoring" | "diagnosis" | Monitoring is the thing we beat |
| "dashboard" | "console" | A dashboard shows; a console acts |
| "alert" | "anomaly" / "diagnosis" | Alerts are what the baseline produces |
| "predicts" | "detects" | We detect present degradation. Prediction is Icebox. |
| "real-time AI" | "statistical detection, LLM diagnosis" | Precision is the point |
