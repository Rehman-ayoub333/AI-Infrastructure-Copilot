# AI agent design

**The agent is the answer to "is this just a wrapper?"** Design it so that question answers
itself on screen.

**Non-negotiable:** the LLM **never detects**. Detection is median/MAD + persistence (M-05,
M-06). The agent runs *after* a detector fires and answers a different question: **why**.

---

## 1. Why the LLM is not in the detection path

Three independent reasons — say all three on stage.

1. **Cost.** Detection runs on every window forever. An LLM call per window is unaffordable and
   dishonest to claim as production-viable.
2. **Correctness.** Cross-rank robust statistics is a task statistics does *better* than a
   language model. Putting an LLM there would be worse *and* more expensive.
3. **Reproducibility.** The benchmark must be deterministic. A sampled model in the detection
   path makes time-to-detect non-reproducible, which destroys the credibility artifact.

**What the LLM is genuinely good at, and is used for:** correlating heterogeneous evidence into
a causal story, and knowing which evidence would *discriminate* between competing hypotheses.

---

## 2. Agent contract

```
diagnose(anomaly: Anomaly, store: Store) -> Diagnosis
```

| Property | Value |
|---|---|
| Model | `claude-sonnet-5` |
| ~~Temperature~~ | ~~0~~ — **REMOVED on this model; returns 400.** See §11 |
| Max tool calls | **5** (`agent_max_tool_calls`) — was 8; ~2 calls/turn, so 5 ≈ 3 round trips |
| Min tool calls | **2**, enforced by a push-back turn |
| Wall-clock budget | **< 30 s, p95** — derived below. ⛔ **NOT MET: 63 s median measured** |
| Network failure | → deterministic fallback, `used_fallback=True` |
| Raises | **never** — all exceptions become a fallback diagnosis |

### The 30 s budget is DERIVED, not chosen

The old 15 s was **guessed during planning, before anyone had run the model.** It had no source,
and the first live run came in at 55 s against it.

30 s is derived from the one constraint that actually exists: **`DEMO_PLAN.md` gives the agent
the 1:35–2:05 segment — exactly 30 seconds of stage time.** The diagnosis must complete inside
its own segment. That is the whole derivation, and it is the only number in this document that
the demo can actually enforce.

Anything faster is comfort, not requirement. Anything slower runs into the cost meter beat.

### The budget is not met, and the number is 63 s

Measured over five live runs (§11b): **51.2 / 58.2 / 63.0 / 65.1 / 75.4 s.** Median 63.0 s.

`agent_max_tool_calls` was cut 8 → 5 to close the gap and **it did not work, because the diagnosis
of the cause was wrong.** The run that used only 3 tool calls still took 51.2 s — the ceiling never
bound. Latency is adaptive thinking per turn, not round trips, and reasoning effort is not being
traded away for stage seconds.

So this row stays red rather than being quietly relaxed to fit. The demo covers the gap by playing
a **pre-recorded** run, stated as recorded — `demo/RECORDED_RUN.md`. The 5-call ceiling is kept
anyway: it bounds worst-case spend, which is a thing it genuinely does.

---

## 3. Tool inventory

Every tool returns real columns. Substrate B tools carry `provenance`.

| # | Tool | Substrate | Returns | Discriminates |
|---|---|---|---|---|
| T1 | `compare_workers` | A | per-worker median + divergence over a range | is the suspect an outlier, or did the whole cohort shift? |
| T2 | `get_worker_timeline` | A | suspect vs cohort median series | **persistent vs transient** — determines `AnomalyClass` |
| T3 | `get_worker_baseline` | A | the worker's own baseline divergence + delta | **was it always slow, or did it change?** — the D-22 question |
| T4 | `get_machine_context` | B | `machine_num_worker`, `load_1`, `cpu_iowait`, `machine_gpu` | host oversubscribed vs device fault |
| T5 | `get_colocated_instances` | B | peers on the same machine, overlapping lifetimes | is a co-tenant responsible? |
| T6 | `get_gpu_sharing` | B | peers on the same `machine` + `gpu_name` | GPU-share contention vs host interference |
| T7 | `get_resource_plan_vs_actual` | B | `plan_gpu` vs `gpu_wrk_util`, cpu, mem | resource mismatch; reclaimable capacity |
| T8 | `get_machine_spec` | B | `gpu_type`, `cap_gpu` | `MISC` (K40m/K80/M60) vs V100/T4 — hardware heterogeneity |

**T3 is the most important tool and did not exist before validation.** It answers the question
that separates job_1 worker 0 from job_2 worker 5, and the whole detection correction (D-22)
rests on it. The agent must be able to reason about it explicitly.

### Tool result envelope

```json
{ "ok": true,
  "substrate": "B",
  "provenance": "tier_b_cluster_context",
  "caveat": "same cluster, different jobs; NOT linked to the Substrate A worker",
  "data": { }
}
```

**Token budget.** Every tool downsamples, aggregates, and rounds. Hard cap ~800 tokens per
result. An agent that blows its context on raw rows is useless, and the console cannot render a
50-row dump anyway.

**Errors never raise.** `{"ok": false, "error": "..."}` lets the model recover and try something
else instead of killing the diagnosis mid-demo.

---

## 4. Reasoning workflow

```
  Anomaly
     │
     ▼
  ┌─────────────────────────────────────────────────────────────┐
  │ TURN 1 — orient                                              │
  │   system prompt + anomaly + detector context                 │
  │   model forms an initial hypothesis                          │
  └────────────────────────┬────────────────────────────────────┘
                           ▼
  ┌─────────────────────────────────────────────────────────────┐
  │ LOOP (2–5 calls)                                             │
  │   1. choose the tool whose result would DISCRIMINATE between │
  │      the leading hypothesis and its alternatives             │
  │   2. execute → append Evidence{tool, query, finding,          │
  │                                supports_hypothesis}          │
  │   3. if contradicted → revise hypothesis, continue           │
  │      if confirmed and sufficient → conclude                  │
  └────────────────────────┬────────────────────────────────────┘
                           ▼
  ┌─────────────────────────────────────────────────────────────┐
  │ CONCLUDE — structured JSON                                   │
  │   fault_class, culprit_*, confidence, explanation,           │
  │   alternatives_considered[]                                  │
  └────────────────────────┬────────────────────────────────────┘
                           ▼
                       Diagnosis
```

**Guard rails**

| Guard | Behaviour |
|---|---|
| Concludes before 2 tool calls | one push-back turn: *"you have not gathered evidence yet"*. Then accept. |
| Exceeds 5 calls | force conclusion from evidence so far (`tool_choice` pinned to `submit_diagnosis`), cap confidence at 0.5 |
| Malformed JSON | one repair turn, then fallback |
| Empty `alternatives_considered` | one repair turn asking for one, then **accept anyway** — a correct fault class is not worth discarding over a presentational field (§11b) |
| Any exception | fallback, `used_fallback=True` |

**Never loop more than one repair.** A retry storm on stage is worse than a fallback.

---

## 5. Prompt architecture

Three parts, all in `agent/prompts.py` so they can be diffed without touching loop logic.

### System prompt — required content

1. **Role.** Experienced SRE on call for a GPU training cluster.
2. **Task.** A statistical detector fired. Determine root cause and name the culprit.
3. **Method.** Hypothesise → identify *discriminating* evidence → query → evaluate honestly →
   repeat.
4. **Fault vocabulary** — the seven evidenced classes only. *"Use `unknown` rather than forcing
   a poor fit."*
5. **The substrate rule** — verbatim:
   > *Substrate B results describe the same cluster but different jobs. You may use them to
   > reason about plausible causes. You must NOT state that a Substrate B fact caused the
   > Substrate A anomaly. Say "consistent with" or "the cluster shows", never "because".*
6. **Calibration.** *"Report calibrated confidence. If you are 60 % sure, say 60 %. An
   overconfident wrong answer is worse than an uncertain right one. Do not inflate to sound
   authoritative."*
7. **Discriminating evidence.** *"Evidence that could only be explained by one hypothesis is
   worth far more than evidence consistent with several. Prefer tools that rule things out."*
8. **Output.** 2–3 sentence explanation for someone woken at 3 a.m. Specific. Actionable.

### Anomaly template
Detector, class (SILENT/LOUD), job, suspect rank, divergence, **baseline divergence and delta**,
run length, cohort median, timestamp.

### Conclusion schema
Strict JSON. Parsed with pydantic; a parse failure triggers the single repair turn.

---

## 6. Safety constraints

| # | Constraint | Enforcement |
|---|---|---|
| S1 | **Never asserts cross-substrate causation** | prompt §5 + `provenance` on every result + console chip |
| S2 | **Never detects anomalies** | agent is only ever invoked with an existing `Anomaly` |
| S3 | **Never executes anything** | tools are read-only by construction; no write tool exists |
| S4 | **Confidence never post-processed upward** | code review; `min()` only, never `max()` |
| S5 | **Bounded cost** | ≤ 8 tool calls, ≤ 15 s, temperature 0 |
| S6 | **No PII / secrets in context** | dataset is already desensitised; never inject env vars |
| S7 | **Deterministic under failure** | fallback is pure rules |
| S8 | **Fallback is visible, never hidden** | `used_fallback` surfaced as an `OFFLINE` chip |
| S9 | **Not a chatbot** | no free-text user input path into the agent, at all |

**S9 deserves emphasis.** There is no "ask the agent" box in the product. The agent is invoked
by a detector, not by a person. That is a deliberate product decision and a scoring argument —
a chat box would reframe the whole thing as a wrapper.

---

## 7. Fallback design

Deterministic rules, used when `agent_enabled=false`, no API key, or any failure.

| Anomaly signature | Fault class |
|---|---|
| SILENT + high `machine_num_worker` | `COLOCATION_INTERFERENCE` |
| SILENT + `plan_gpu` < 100 + GPU-sharing peers | `GPU_SHARE_CONTENTION` |
| SILENT + `gpu_type == MISC` | `HARDWARE_HETEROGENEITY` |
| SILENT + high `cpu_iowait` | `IO_STARVATION` |
| SILENT + no supporting signal | `SILENT_STRAGGLER` |
| LOUD | `SILENT_STRAGGLER` + `anomaly_class=LOUD` |
| otherwise | `UNKNOWN` |

`used_fallback=True`, **confidence capped at 0.6**. It should not pretend to the agent's
certainty, and a visible confidence drop is an honest signal rather than a weakness.

**Rehearse this path.** Pull the API key, run `make demo-offline`, confirm nothing visibly
breaks. This is the cheapest insurance in the project.

---

## 8. Evidence chain as a demo asset

The chain is rendered live, one entry at a time, staggered 40 ms. It is the single clearest
proof the system reasons rather than templates.

**Design implications on the agent, not just the UI**

- Findings must be **one short sentence**. Long findings are unreadable at 10 m.
- `supports_hypothesis=false` entries are rendered **more prominently**. Instruct the model to
  report contradicting evidence explicitly rather than quietly moving on.
- `alternatives_considered` must be non-empty. Judges consistently find ruled-out hypotheses
  more persuasive than the conclusion.
- Tool *arguments* are rendered as texture (mono, small). They signal "real query" without
  needing to be read.

---

## 9. Evaluation

The agent is **not** scored on detection — the detector owns that. It is scored on:

| Metric | Target | Method |
|---|---|---|
| Tool calls before conclusion | ≥ 2 (median 3–4) | logged per run |
| Correct fault class | ≥ 70 % on Substrate B labelled cases | vs derived labels |
| Confidence calibration | mean confidence ≈ accuracy (±0.15) | reliability check across runs — **MET: 0.50 mean vs 0.60 accuracy, gap 0.10** (§11b, n=5) |
| Contradicting evidence surfaced | ≥ 1 in ≥ 50 % of runs | logged |
| Fallback correctness | valid `Diagnosis` for every anomaly type | unit tests |
| Latency | ~~p95 < 15 s~~ **p95 < 30 s**, derived (§2) | ⛔ **NOT MET: 63 s median measured** (§11b) |

**Calibration is the one to lead with.** *"Our agent's stated confidence matches its actual
accuracy"* is a stronger claim to an infrastructure audience than a raw accuracy number, and it
is the direct answer to "what if it's wrong?"

---

## 11. Live runs observed — 2026-08-06

Two rounds are recorded here, **and both are kept.** The first ran against a tool that handed the
model a wrong number; the second against the corrected tool. The contrast is the point: the same
model, reasoning soundly both times, reaches different conclusions because the evidence it was
given differed. That is what a tool bug actually costs, and it is not visible from either run
alone.

### 11a. First run — the tool was wrong

**First execution against the real model.** Everything before this was a scripted client, which
cannot test the two things that matter most here: whether the model actually reaches for the
right tools, and whether it obeys the substrate rule in prose it wrote itself.

| | |
|---|---|
| Date | 2026-08-06 |
| Model | `claude-sonnet-5` |
| Anomaly | `persistence-job_1-600-rank0` (real detector output) |
| Turns / tool calls | 5 turns, **7 tool calls** (model batches ~2 per turn) |
| Tool sequence | `get_worker_baseline(0)` → `get_worker_timeline(0)` → `compare_workers` → `get_worker_baseline(1)` → `get_worker_baseline(2)` → `get_machine_spec` → `get_resource_plan_vs_actual` |
| Push-back turn | **did not fire** — the model gathered evidence unprompted |
| Wall clock | **55.1 s** |
| Tokens | 32,408 in / 4,269 out |
| Result | `used_fallback=False`, 7-entry evidence chain, 3 alternatives considered |

**It reached for `get_worker_baseline` first, unprompted** — the D-22 tool, exactly as the prompt
intends. It then checked ranks 1 and 2 *against* the same tool to test whether rank 0 was
isolated. That is discriminating evidence-gathering, not narration.

### ✅ R-05 verdict: PASS

Two `because` hits, both judged in context and both **Substrate A → Substrate A**:

> *"Pure silent_straggler unique to rank 0 — rejected **because** ranks 1 and 2 show statistically
> identical baseline-shift magnitudes"*

That is one Substrate A measurement ruling out another. On the Substrate B claim it wrote, unasked:

> *"colocation_interference / gpu_share_contention — **cannot be confirmed since Substrate A ranks
> have no join key to Substrate B instances**; only noted as plausible cluster-level context, not
> causal"*

…and used *"consistent with"* for the hardware observation. **The model volunteered the join-key
limitation in its own words.** No cross-substrate causation was asserted. The four enforcement
layers held on their first contact with a real model.

### Three defects the live run exposed

**1. `temperature=0` is gone, and §2 of this document was wrong.** `claude-sonnet-5` **removed**
the `temperature` parameter — passing it returns `400 invalid_request_error: temperature is
deprecated for this model`. §2 mandated it for reproducibility. It is removed from the code.

The never-raises guarantee is what caught this: the 400 became a fallback diagnosis with
`used_fallback=True` and no traceback. The safety net worked on its first real failure.

**Reproducibility is not lost, because it never rested here.** The detector is pure statistics and
never calls a model; the benchmark scores detector output only; the agent runs *after* detection
to explain. No benchmark number depends on this call. Losing `temperature` exposed that
architecture rather than changing it.

**2. ⛔ Latency is 55 s against a 15 s p95 budget — 3.7× over.** Not close, and not fixable by
tuning alone: thinking is on by default on this model class and the model batches tool calls
across 5 turns. Options, in order of preference: lower `output_config.effort`, cut the tool
budget, or restate the budget honestly. **This is unresolved and blocks the demo pacing in
`SYSTEM_DESIGN.md` §5.**

**3. `get_worker_baseline` handed the model a verdict that contradicted the detector.** The tool
compared *run-wide* median divergence to the baseline — the delta half of D-22 without the
persistence half. It reported ranks 1 and 2 as having "changed from their own baseline"; the
detector correctly ignores both. The model reasoned honestly from that and concluded
`hardware_heterogeneity` ("a correlated shift across three workers, not one straggler") rather
than `silent_straggler`.

**The model's reasoning was sound; the tool's number was not.** The interpretation string now
states that exceeding the delta is *not* a detection without sustained persistence. The
underlying measurement is still run-wide and should be made per-window — **the fix is
incomplete.**

### What this changes

- Budget exhaustion now forces the **model** to conclude (`tool_choice` pinned to
  `submit_diagnosis`), per §4. The first implementation fell back to rules instead, discarding
  eight real tool results and replacing reasoning with a template.
- `max_tokens` 2048 → 4096. It caps thinking **plus** response together, and thinking is on by
  default here.
- `agent_max_tool_calls = 8` is really ~4 turns, because the model batches. Worth restating in
  turns rather than calls.

---

### 11b. Second round — the tool is fixed, five runs

`get_worker_baseline` now runs the real `DetectorPipeline` and reports **its** verdict. There is
no second implementation of the rule left to drift: the `baselines` constructor parameter that
allowed a caller to inject its own numbers has been deleted outright, and
`TestToolAgreesWithDetector` pins tool verdict == detector emission for every worker in all four
jobs. The tool's own schema description was rewritten too — it had gone on promising fields the
rewrite removed.

Defect 3 is closed. Two further defects surfaced in the process, both of which had been sitting
in the demo path unnoticed:

- **The evidence chain rendered `now None%, delta Nonepp` on the hero case.** `_summarise()` still
  asked for the tool's *old* keys. The diagnosis was right; the sentence describing it — the one
  that goes on the slide — was broken. Nothing caught it because no test read the rendered string.
  Two now do.
- **`alternatives_considered` came back `[]`** despite being `required` with a description reading
  "must not be empty". `required` constrains presence, not length. Added `minItems: 1`, plus one
  repair turn that asks again and then **accepts whatever comes back** — discarding a correct
  fault class over a presentational field would be the worse error.

#### The five runs

| # | latency | tool calls | fault class | confidence |
|---|---|---|---|---|
| 1 | 51.2 s | 3 | `silent_straggler` | 0.55 |
| 2 | 75.4 s | 4 | `hardware_heterogeneity` | 0.40 |
| 3 | 65.1 s | 5 | `silent_straggler` | 0.55 |
| 4 | 58.2 s | 5 | `colocation_interference` | 0.45 |
| 5 — recorded as the demo fixture | 63.0 s | 4 | `silent_straggler` | 0.55 |

**The fix works: run 5's chain is the argument we wanted.**

> `get_worker_baseline(0)` → *baseline 5.64%, peak 14.35%, longest run 3/3 — CHANGED*
> `get_worker_baseline(1)` → *baseline 4.34%, peak 17.14%, longest run 2/3 — no sustained change*

Rank 1 peaks **higher** than rank 0 and is still correctly not a detection. That single contrast
is D-22 and D-20 in two lines, and under the old tool it read the opposite way. The model then
ruled out `hardware_heterogeneity` in its own words — *"a permanently-slower GPU would show flat
elevated divergence from t=0, not a step up at t=600s"* — which is precisely the conclusion the
bad number had pushed it toward in round one.

#### ⚠️ But it reaches `silent_straggler` only 3 times in 5

This must be said plainly, because it would be easy to record the good run and imply it is
typical. **Runs 3 and 4 gathered byte-identical evidence and concluded differently.** With
`temperature` removed from this model class, we have no knob for it.

Why this is survivable, and why it is not swept up:

1. **No measured claim depends on the agent.** The detector never calls a model; `make bench`
   scores detector output only. Detection rate and TTD are identical whichever way the agent
   lands. This was always the architecture (§1) — the variance tests it rather than threatens it.
2. **The dissents are defensible.** Run 2 argued rank 0 was already elevated before t=600 and that
   ranks 0–2 cluster together, so this reads as a standing difference rather than an incident.
   `VALIDATION_REPORT.md` §6.4c independently records that worker 0's margin is minimal. The model
   is disagreeing with a genuinely marginal call, not confabulating.
3. **Confidence tracked it.** Every run landed at 0.40–0.55. Nothing was confidently wrong. A
   well-calibrated 0.55 on a marginal case is the correct output, and §9's calibration
   instruction is what produced it.

The honest framing on stage is *"the detector is deterministic; the explanation is a model, and it
reads this marginal case two ways"* — see `demo/RECORDED_RUN.md`.

#### ⛔ Latency: 5 tool calls did NOT reach the 30 s budget

Measured across the five runs: **51.2 / 58.2 / 63.0 / 65.1 / 75.4 s — median 63.0 s, max 75.4 s.**
Against the derived 30 s budget (§2) that is 2.1× over at the median.

**Reporting this rather than cutting further, because the premise behind the cut was wrong.**
`agent_max_tool_calls` was lowered 8 → 5 on the theory that latency came from round trips. Run 1
used **3** tool calls — well inside even the new budget — and still took 51.2 s. The budget never
bound. The cost is adaptive thinking per turn, and reasoning effort is explicitly not being traded
away to buy stage seconds: depth per call is the product.

So the 30 s budget stands as the **target**, unmet, and the demo covers the gap the way the gap is
actually covered — with a pre-recorded run (`demo/RECORDED_RUN.md`), disclosed as recorded. The
5-call ceiling is kept regardless: it bounds worst-case spend and cost, which it does do.

---

## 10. Future improvements

- Multi-anomaly correlation (several stragglers → one machine)
- Historical memory: "this machine caused three incidents this week"
- Self-critique pass before concluding
- Fine-tuned small model for the classification step, LLM only for narrative
- Tool for cross-job cohort comparison (same `group` tag in `pai_group_tag_table`)
