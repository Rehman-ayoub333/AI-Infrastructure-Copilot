# API contract

**This document exists to prevent one specific failure:** the backend and the console
drifting into different assumptions about the same payload, discovered at 2am when nothing
renders and both sides look correct in isolation.

**Rule:** `src/copilot/models.py` is canonical. `console/src/types.ts` mirrors it. This
document describes the wire format between them. Change all three in the same commit or
do not change any of them.

---

## 1. Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness |
| GET | `/api/scenarios` | List replayable scenarios |
| POST | `/api/run` | Start a scenario run |
| GET | `/api/incidents?limit=50` | Past anomalies + diagnoses |
| GET | `/api/bench/latest` | Most recent benchmark results |
| WS | `/ws/stream` | The live event stream |

There is **one** WebSocket. Do not add a second.

---

## 2. The envelope

Every WebSocket message, without exception:

```json
{
  "type": "anomaly",
  "ts": 1757000512.0,
  "payload": { }
}
```

| Field | Type | Notes |
|---|---|---|
| `type` | string | One of the `EventType` values below |
| `ts` | float | **Virtual** trace time, epoch seconds — not wall clock |
| `payload` | object | Shape determined by `type`, defined in §4 |

The console switches on `type` and casts `payload`. If `type` is unknown, **ignore the
message silently** — a forward-compatible client is one less thing to break on stage.

---

## 3. Event ordering

Guaranteed sequence for a single run:

```
scenario_start
  phase         (baseline 0/5 … 5/5, then detecting)
  sample        (batched, repeating throughout)
  anomaly
  phase         (diagnosing)
  cost          (repeating ~1/s — STARTS AT DETECTION, not at diagnosis)
  diagnosis     (evidence arrives inside this payload)
  phase         (reporting)
  runbook
  ground_truth  ← ALWAYS after diagnosis
scenario_end
```

`cost` starts ticking the moment the detector fires, because waste is computed
from measured degradation and that exists before the agent has finished. It
therefore appears **before** `diagnosis` and **more than once** — do not assume
one cost envelope, and do not assume it follows the diagnosis.

`sample` keeps flowing throughout `diagnosing`. The agent runs off the event loop
(`asyncio.to_thread`); a measured diagnosis takes 51–75 s, so a console that
freezes its chart while waiting has misread the stream, not received a stall.

**The one ordering guarantee that matters:** `ground_truth` is emitted *after* `diagnosis`,
never before. The Act 5 reveal only lands if the agent's answer arrives before the
confirmation. This is asserted in `tests/test_api.py`.

`error` may be emitted at any point and is always followed by a clean close.

---

## 4. Payloads

### `scenario_start`

```json
{
  "scenario": "silent_straggler",
  "description": "One rank 4% slow; nothing crosses a threshold",
  "job_id": "job-001",
  "gpu_count": 64,
  "duration_s": 1800.0,
  "start_ts": 1757000000.0,
  "speed": 60.0
}
```

### `phase`

Run-phase transitions and BASELINE progress.

```json
{
  "phase": "baseline",
  "windows_done": 4,
  "windows_required": 5,
  "progress": 0.8,
  "label": "ESTABLISHING BASELINE - 4/5"
}
```

**The baseline phase is a demo asset, not a loading state.** Render `label`
verbatim and `progress` as a bar. This is the segment the presenter narrates —
*"it is learning what normal looks like for each worker, which is why it will not
page you about the one that has always been slow"* — and it is the only visible
explanation of the single most counter-intuitive thing the detector does.

`windows_required` is `0` for phases with no window count (`diagnosing`,
`reporting`); `progress` is then `0.0`. Do not divide by it.

**On the `baseline` → `detecting` transition only**, the payload also carries
`baselines` — each worker's own baseline divergence, keyed by rank as a string:

```json
{ "phase": "detecting", "windows_done": 5, "windows_required": 5,
  "progress": 1.0, "label": "DETECTING",
  "baselines": {"0": 5.64, "1": 4.34, "5": 8.6, "...": 0} }
```

This feeds `BaselinePanel`, which is **never-cut**. It renders every worker's
baseline beside its current divergence — *including the workers we did not
flag*, because those rows are the point: job_2 worker 5 sitting at +8.6%
baseline and +8% now is how the audience **sees** why we stay silent. Without
this payload, D-22 has to be explained in words instead of pointed at.

Workers that never established a baseline are **absent from the map**, not zero
— rendering a missing baseline as `0.0` would read as "normal".

**On every closed window during `detecting`**, the payload carries `runs` — each
worker's LONGEST consecutive run over both gates — and `runs_required`:

```json
{ "phase": "detecting", "windows_done": 12, "windows_required": 5,
  "progress": 1.0, "label": "DETECTING",
  "runs": {"0": 3, "1": 2, "2": 2, "6": 1, "...": 0}, "runs_required": 3 }
```

This is the **persistence** half of D-22, and `BaselinePanel` is misleading
without it. Measured on job_1: rank 1's delta is *larger* than rank 0's and rank
1 is correctly not flagged, because its longest run reached 2 against the 3
required. A panel showing delta alone tells the viewer the detector picked the
wrong worker.

The LONGEST run, not the live counter: the live value resets to 0 on any failed
window, so by the end of a run it is 0 for everyone and explains nothing.

### `sample` — **batched**

Never one envelope per sample. The backend aggregates per tick. Target ≤ 20 messages/sec
at `speed=60`.

```json
{
  "tick_ts": 1757000030.0,
  "cohort_median": 412.3,
  "suspect_rank": null,
  "suspect_value": null,
  "nodes": [
    { "node_id": "gpu-0001", "rank": 0, "value": 411.8, "status": "nominal" }
  ]
}
```

| Field | Notes |
|---|---|
| `cohort_median` | Feeds the chart's cohort line. Always present. |
| `suspect_rank` / `suspect_value` | **`null` until an anomaly exists.** The suspect line *appearing* is the Act 1 beat — do not send a flat placeholder before then. |
| `nodes` | One entry per node. `status` ∈ `nominal` \| `warn` \| `critical` \| `confirmed`. |

### `anomaly`

Serialised `Anomaly` (see `models.py`).

```json
{
  "anomaly_id": "straggler-job-001-1757000510-rank47",
  "detected_ts": 1757000510.0,
  "onset_ts": 1757000420.0,
  "detector": "straggler",
  "job_id": "job-001",
  "suspect_node": "gpu-0031",
  "suspect_device": "gpu-3",
  "suspect_rank": 47,
  "metric": "iteration_time_ms",
  "score": 0.83,
  "severity": "warning",
  "summary": "Rank 47 iteration time 4.1% above cohort median",
  "context": {
    "cohort_median": 412.3,
    "rank_median": 429.2,
    "divergence_pct": 4.1,
    "modified_z": 5.7
  }
}
```

`context` keys vary by detector. The console renders them generically — **never index a
specific key without a null guard.**

### `diagnosis`

Serialised `Diagnosis`, including the full `evidence` array.

```json
{
  "diagnosis_id": "diag-0001",
  "anomaly_id": "straggler-job-001-1757000510-rank47",
  "created_ts": 1757000512.0,
  "fault_class": "nic_degradation",
  "culprit_node": "gpu-0031",
  "culprit_device": "gpu-3",
  "culprit_rank": 47,
  "confidence": 0.78,
  "explanation": "Rank 47's network receive throughput dropped 18% at the same time its iteration time diverged, while its thermal profile stayed nominal. Neighbouring nodes on the same switch are unaffected, so this is device-local rather than fabric-wide.",
  "evidence": [
    {
      "step": 1,
      "tool": "compare_ranks",
      "query": { "metric": "iteration_time_ms", "start_ts": 1757000400.0, "end_ts": 1757000510.0 },
      "finding": "Rank 47 median 4.1% above cohort; all other ranks within 0.6%.",
      "supports_hypothesis": true
    },
    {
      "step": 2,
      "tool": "query_metric_window",
      "query": { "metric": "gpu_temp_c", "rank": 47 },
      "finding": "Temperature nominal at 71C. Thermal hypothesis ruled out.",
      "supports_hypothesis": false
    }
  ],
  "alternatives_considered": [
    "thermal_throttle - ruled out, temperature nominal and stable",
    "nvlink_fault - ruled out, no NVLink error counter increase"
  ],
  "used_fallback": false
}
```

**Console requirements:**

- `evidence` may arrive complete. Stagger it client-side at 40ms so it reads as reasoning,
  not as a transcript.
- `supports_hypothesis: false` renders **more prominently** than `true`.
- `used_fallback: true` must be visibly surfaced. Never hide it.

### `cost`

Emitted roughly once per second while an anomaly is active.

```json
{
  "anomaly_id": "persistence-job_1-600-rank0",
  "gpu_count": 10,
  "degradation_factor": 0.1225,
  "burn_rate_gpu_hours_per_min": 0.0204,
  "elapsed_waste_gpu_hours": 0.204,
  "projected_waste_gpu_hours": 0.408,
  "usd_per_gpu_hour": null,
  "price_source": null,
  "burn_rate_usd_per_min": null,
  "elapsed_waste_usd": null,
  "projected_waste_usd": null,
  "estimated": true
}
```

**THE UNIT IS GPU-HOURS.** The `*_gpu_hours` fields are the headline and are always present —
they are measured from the trace. The dollar fields are an optional overlay and are `null`
unless an operator configured a price **together with its source**; `config.py` refuses one
without the other. No GPU-hour price is cited anywhere in this project (`DATA_ANALYSIS.md`
B-07), and the previous `2.50` default had no provenance while silently multiplying every
figure on screen.

Render the dollar row **only** when `burn_rate_usd_per_min !== null`, and show `price_source`
beside it. **Never substitute a default price console-side.**

`estimated: true` **must** render an `ESTIMATED` chip. Non-negotiable — see `FEATURES.md`
FT-11. Any run carrying dollars is `estimated: true` by construction: a price is an input we
did not measure.

### `runbook`

```json
{
  "runbook_id": "rb-0001",
  "diagnosis_id": "diag-0001",
  "created_ts": 1757000513.0,
  "title": "Remediate NIC degradation on gpu-0031",
  "steps": [
    {
      "order": 1,
      "action": "Cordon node gpu-0031",
      "command": "kubectl cordon gpu-0031",
      "rationale": "Stops the scheduler placing new work on the faulty node.",
      "risk": "low",
      "automatable": true
    }
  ],
  "estimated_recovery_min": 12.0,
  "estimated_savings_gpu_hours": 0.408,
  "estimated_savings_usd": null
}
```

Invariant: `automatable: true` appears **only** where `risk: "low"`. If the console sees
otherwise, that is a backend contract violation — surface it loudly in dev rather than
rendering it quietly.

### `ground_truth`

```json
{
  "incident_id": "synthetic-silent-straggler-001",
  "source": "synthetic",
  "onset_ts": 1757000420.0,
  "culprit_node": "gpu-0031",
  "culprit_device": "gpu-3",
  "culprit_rank": 47,
  "fault_class": "nic_degradation",
  "match": true,
  "culprit_match": true,
  "fault_class_match": true,
  "time_to_detect_s": 90.0
}
```

`match` is the headline. On `false`, the console renders in `warn` and shows what the truth
was — **do not hide a miss.** An honest miss handled calmly is survivable; a hidden one
discovered by a judge is not.

### `scenario_end`

```json
{
  "scenario": "silent_straggler",
  "end_ts": 1757001800.0,
  "anomalies_detected": 1,
  "false_positives": 0
}
```

### `error`

```json
{ "code": "agent_unavailable", "message": "...", "recoverable": true }
```

`recoverable: true` → the run continues, typically via the fallback path. The console shows
a small marker and **holds its last frame**. It never blanks.

---

## 5. REST payloads

### `GET /api/scenarios`

```json
[{ "name": "healthy", "description": "No fault injected", "duration_s": 1800.0, "gpu_count": 64 }]
```

`healthy` should be **first** — being able to show the console sitting quietly with nothing
wrong is a real answer to "what's your false-positive rate?"

### `POST /api/run`

Request `{ "scenario": "silent_straggler", "seed": 1337, "speed": 60.0 }` →
Response `{ "run_id": "run-0001", "job_id": "job-001" }`

### `GET /api/bench/latest`

Serialised `BenchmarkReport` plus a `summary` block:

```json
{
  "run_ts": 1757000000.0,
  "dataset": "synthetic",
  "incident_count": 25,
  "summary": {
    "baseline": { "detection_rate": 0.36, "median_ttd_s": 1840.0, "culprit_accuracy": 0.0, "false_positives_per_day": 4.2 },
    "copilot":  { "detection_rate": 0.92, "median_ttd_s": 90.0,   "culprit_accuracy": 0.84, "false_positives_per_day": 0.3 }
  },
  "results": []
}
```

Numbers above are **illustrative placeholders**. Report whatever the harness actually
produces, including unflattering results.

---

## 6. Keeping the three in sync

| Change | Update, in one commit |
|---|---|
| New field | `models.py` → `types.ts` → this doc |
| New event type | `EventType` enum → `types.ts` → §3 ordering → console switch |
| Renamed field | All three, plus every consumer. Grep before you commit. |

**Drift check before wiring the console:** every key in §4 exists in `types.ts` with a
matching type. Ten minutes here saves an evening later.
