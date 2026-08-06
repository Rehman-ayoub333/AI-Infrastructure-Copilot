# Risk analysis

Ordered by expected damage. Severity × likelihood, not severity alone.

**Legend:** 🔴 project-ending · 🟠 major rework · 🟡 degrades quality · 🟢 annoyance

---

## Tier 1 — could end the project

### R-01 🔴 Substrate B has too few usable cohorts

**Risk.** Fewer than ~500 tasks with `inst_num ≥ 4` and `task_name='worker'`. Then the
attribution half of `SYSTEM_DESIGN.md` §2 collapses, and "root cause analysis" reduces to
"detection plus illustration."

**Likelihood** Medium — unmeasured. **Impact** Removes a core pipeline stage.

**Detection** V-05. **Ten minutes of compute.**

**Mitigation**
1. Run V-05 **before** committing to Substrate B work.
2. If < 500 cohorts: pivot to **detection + cost + benchmark only**, and reframe honestly —
   *"we detect and price; attribution needs telemetry this trace doesn't carry."*
3. Fallback narrative is still strong: the threshold arithmetic is the pitch, not attribution.

**Owner** human, blocked on shell.

---

### R-02 🔴 Phase 0 re-validation fails under the corrected rule

**Risk.** The 7-slice sample of job_1 and 4-slice sample of job_2 do not hold across all 300/240
windows. Worker 0's divergence may be less persistent than sampled; job_2 worker 5 may still
trip the corrected rule.

**Likelihood** Low-medium — figure corroborates, but 2.3 % sampling.

**Detection** V-01, V-02 via `scripts/validate_phase0.py` (exits non-zero on failure).

**Mitigation**
1. **Do not write detector code until this passes.**
2. If worker 0 is not persistent → the project's hero case is gone; search the CoV corpus for a
   better exemplar before rebuilding the narrative.
3. If job_2 w5 still fires → tune `straggler_delta_pct` upward; if no setting separates them,
   the delta approach is wrong and needs online changepoint detection instead.

**Owner** human, blocked on shell.

---

### R-03 🔴 lablab disallows pre-existing work

**Risk.** Repo scaffolded ~5 weeks early may be disqualifying, or the substance may need
rebuilding inside the window.

**Likelihood** Medium. **Impact** Total, if disqualifying.

**Mitigation**
1. **Read the guidelines this week** (B-01).
2. If restricted: this repo becomes design documentation (usually permitted) and code is written
   during the window. Rebuilding from a complete blueprint is ~3× faster than designing fresh —
   the planning work is not wasted.
3. Keep a clean-room branch strategy ready.

**Owner** human. **This is the single highest-value unresolved item.**

---

### R-04 🔴 Solo capacity vs scope

**Risk.** ~105–140 h of work across a 7-day window is 15–20 h/day alone, while also learning a
dataset and debugging an environment.

**Likelihood** **High** if solo. **Impact** Incomplete demo.

**Mitigation**
1. Recruit 2 people (B-03). Also required for on-site track assignment.
2. Otherwise cut per `IMPLEMENTATION_ROADMAP.md` triage — **decide on day 1, not day 5**.
3. Protect the never-cut six: divergence · persistence · benchmark · agent · cost · offline demo.

---

## Tier 2 — major rework

### R-05 🟠 Cross-substrate causation is asserted by accident

**Risk.** The agent, the console, or the presenter says "worker 0 was slow *because* of
co-location," when no join exists. A knowledgeable judge catches it and the whole project's
credibility drops.

**Likelihood** **Medium-high** — the natural phrasing is the wrong phrasing.

**Mitigation — four independent layers**, because one will fail:
1. `provenance` + `caveat` on every Substrate B tool result
2. Explicit prohibition in the system prompt ("consistent with", never "because")
3. Visible provenance chip in the console
4. Rehearsed presenter language

**Detection** Review agent transcripts during rehearsal. Grep the deck for "because".

---

### R-06 🟠 Benchmark circularity objection

**Risk.** Labels derived by the algorithm being evaluated. A researcher-minded judge will spot
it immediately.

**Likelihood** Medium-high at an event with academic attendees.

**Mitigation**
1. **Volunteer it before it is asked** (`BENCHMARK_DESIGN.md` §4).
2. Lean on the independent README cross-check.
3. Emphasise `job_2` as a pure control — no derivation involved in counting false positives.
4. Report the *gap* between systems, which circularity would inflate equally.

---

### R-07 🟠 Corpus too small for percentages

**Risk.** ~10 labelled episodes. "100 % detection" over 3 cases is not a result.

**Likelihood** High.

**Mitigation**
1. Expand via the CoV corpus (V-04, 100 jobs).
2. **Report per-case, not percentages**, if n < 10.
3. Consider injecting synthetic degradation into `job_2` at known onsets — real noise floor,
   unlimited labelled positives. Clearly labelled as semi-synthetic.

---

### R-08 🟠 Environment never comes up

**Risk.** The sandbox has been unavailable for an entire session. Without a shell there is no
validation, no benchmark, no demo.

**Likelihood** Currently **realised**.

**Mitigation**
1. Run locally: `python scripts/validate_phase0.py --data ../clusterdata` (needs pandas, numpy,
   duckdb). **Does not require the sandbox.**
2. WSL2 with the repo on the Linux filesystem, not `/mnt/f`.
3. Budget 2–3 h for `make setup` on first run and expect to spend it.

---

## Tier 3 — quality degradation

| # | Risk | Sev | Mitigation |
|---|---|---|---|
| R-09 | Demo fails live | 🟡 | Backup video by day 6. Play it if anything is uncertain. Local replay only; airplane mode. |
| R-10 | Agent concludes without tool calls | 🟡 | Push-back turn; assert ≥2 in tests; fallback populates a minimal chain |
| R-11 | Frames drop during the reveal | 🟡 | Backend batching → ring buffer → 10 Hz grid. Profile before, not after. |
| R-12 | Chart Y auto-scales, inflating 10 % | 🟡 | Fixed domain, asserted in review. A misleading chart is worse than no chart. |
| R-13 | `estimated` / `used_fallback` hidden | 🟡 | Contract violation; test asserts they render |
| R-14 | Ragged cohorts crash the detector | 🟡 | Recount per window; abstain below 4 (D-23) — **measured in job_2** |
| R-15 | Zero-variance series produce spurious z-scores | 🟡 | `min_variance_for_window` (D-23) — **measured in job_2 w0 tail** |
| R-16 | Joining on `inst_id` | 🟡 | It is a **job** id. Documented in 3 places; assert zero orphans |
| R-17 | shadcn `@latest` vs Tailwind v4 | 🟡 | Use `@canary`. Decide early, not on day 5. |
| R-18 | `geist` npm package breaks under Vite | 🟢 | Fontsource instead. Already fixed. |
| R-19 | GPU-hour price unsourced | 🟡 | B-07 — someone in that room prices GPUs for a living |
| R-20 | Sponsor tracks don't fit | 🟡 | Keep compute/storage layer swappable until announced |

---

## Risk-to-decision map

| Risk | Decides |
|---|---|
| R-01 | Whether Substrate B / attribution exists at all |
| R-02 | Whether the project proceeds as designed |
| R-03 | Whether this repo is usable |
| R-04 | Final scope |
| R-05 | How the agent and presenter phrase causation |
| R-07 | Whether results are percentages or per-case |

**R-01, R-02, R-03 are all resolvable this week and all block meaningful implementation.
Resolve them before writing code.**

---

## Residual risk after mitigation

Assuming R-01…R-04 resolve favourably, the largest remaining risk is **R-05 — accidental
overclaim.** It is a discipline problem, not a technical one, which makes it easy to
under-weight. It is mitigated in four independent layers precisely because discipline fails
under stage pressure.

**The project's credibility rests more on what we refuse to claim than on what we build.**
