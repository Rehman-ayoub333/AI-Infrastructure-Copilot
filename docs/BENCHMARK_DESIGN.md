# Benchmark design

**This is the credibility artifact.** Anyone can build a nice console. Almost nobody in a
hackathon produces a measured comparison against a fairly-implemented baseline on labelled
ground truth. Protect the time for it.

---

## 1. What we are proving, precisely

> **Claim.** A worker that degrades relative to its own baseline, while remaining inside the
> range healthy peers legitimately occupy, is detectable by cross-rank statistics with
> persistence scoring, and is **not** detectable by static threshold alerting at any threshold
> setting.

Note what is **not** claimed:
- Not that we beat threshold alerting on *all* anomalies — we concede loud transients.
- Not that we diagnose hardware faults — the data has no such signals.
- Not that labels are hand-annotated — they are derived by a published method.

**Scoping the claim tightly is what makes it survivable under questioning.**

---

## 2. Evidence classes — report separately, concede one

| Class | Example | Baseline | Us |
|---|---|---|---|
| **LOUD** transient | job_1 w6, >2× for ~150 s | **detects** | detects |
| **SILENT** persistent | job_1 w0, +10 % for ~2,500 s | **misses at every threshold** | detects |
| **STABLE-SLOW** (control) | job_2 w5, +8–9 % always | fires (false positive) | **correctly silent** |

**The third row is the most valuable and the least obvious.** It shows we are not merely more
sensitive — we are more *specific*. A naive "more sensitive detector" claim invites the reply
*"so you alert more often."* This row pre-empts it with measurement.

---

## 3. Corpus

### Substrate A — primary

| Source | Contributes | Ground truth |
|---|---|---|
| `job_1_norm.csv` | 1 SILENT (w0) + 1 LOUD (w6) | measured + README |
| `job_2_norm.csv` | **negative control**, incl. stable-slow w5 | README: no clear straggler |
| `job_3_norm.csv` | multiple stragglers | README |
| `job_4_norm.csv` | multiple, fluctuating | README |
| `coefficient_variation.csv` | 100 jobs × 10 workers, CoV episodes | derived |

Estimated: **~10–20 episodes from jobs 1–4**, plus **[UNVERIFIED — V-04]** from the CoV corpus.

### Substrate B — secondary, scale

Tasks with `inst_num ≥ 4` and `task_name='worker'`; instance-duration spread. **Contributes
scale and attribution accuracy, not time-to-detect** (no time series). Viability gated on V-05.

---

## 4. Label derivation — the method, published

No hand-annotated labels exist. We derive them and say so.

```
1. Per worker, compute divergence from cohort median per NON-OVERLAPPING
   120 s window.
2. baseline_i = median divergence over the first 5 windows.   ← 5, not 10 (D-24)
3. SILENT  : (divergence − baseline_i) > 5 pp AND divergence > 8 %
             for ≥ 3 consecutive windows.
             onset = first window of the run.
4. LOUD    : any sample > 1.5 × cohort median. onset = FIRST such sample.
5. Cross-check every derived label against the dataset README's prose.
6. Disagreements are RECORDED, not discarded silently.
```

**Do not hardcode those numbers anywhere.** `bench/labels.py::derivation_method()` builds the
string from `Settings`, because a hardcoded copy is precisely how the Phase 0 gate came to claim
a 10-window baseline while the detector used 5. A label that misstates how it was produced is
worse than no label — it still looks reproducible.

**Measured corpus (T-12):** 19 labels — 13 SILENT, 6 LOUD — across jobs 1, 3 and 4, and
**zero on job_2**. The README cross-check agrees on **4 of 4 jobs**, with no disagreements to
record. Note job_4 alone contributes 15 of the 19, so percentages over the whole corpus are
dominated by one job; report per-class and per-job, per §10.

Every `IncidentLabel` carries `derived=True`, `derivation_method`, and
`agrees_with_published`.

**On stage:** *"Labels derived from published data by a stated method, cross-validated against
the authors' own descriptions."* Honest, reproducible, defensible. Claiming hand-annotated
incidents would not be.

### The circularity objection — and the answer

A sharp reviewer will note that deriving labels with the same algorithm we are evaluating is
circular. **They are right, and it must be addressed head-on.** Three mitigations:

1. **The README cross-check is independent.** The dataset authors identified stragglers in jobs
   1, 3, 4 and none in job 2, without our algorithm. Agreement with an independent source is
   real evidence.
2. **The baseline is evaluated on the same labels.** Circularity would inflate both systems
   equally; the *gap* between them is what we report.
3. **`job_2` is a pure negative control.** No label derivation is involved in scoring false
   positives — we simply count detections on a job the authors call clean.

**Say this before a judge raises it.** Volunteering the weakness converts an attack into a
credibility gain.

---

## 5. Baseline — implemented fairly

Static threshold on absolute `batch_time_norm`, **swept 400–900 in steps of 20**, reporting the
**best achievable operating point** by F1.

**Not one arbitrary threshold. Its optimum.**

| Advantage granted | Why |
|---|---|
| Best-case threshold | proving failure at its optimum is far stronger |
| Generous 600 s deadline | detection latency is not the argument |
| Credit for detection without naming a culprit | it structurally cannot attribute |
| Fault class marked **N/A**, not 0 % | it never attempts classification; scoring 0 implies it tried and failed |

**If we can only win against a crippled baseline, we have not won.** This audience has
personally configured exactly this alerting in production.

---

## 6. Metrics

| Metric | Definition | Reported |
|---|---|---|
| Detection rate | detected before deadline / labelled | **split by class** |
| Median TTD | `detected_ts − onset_ts`, seconds | SILENT and LOUD separately |
| Culprit accuracy | correct worker id | both systems |
| **False positives on control** | detections on `job_2` | **the headline honesty metric** |
| Specificity | 1 − FP rate across all windows | both |
| Fault-class accuracy | vs derived class | ours; N/A for baseline |
| Attribution accuracy | correct machine (Substrate B) | ours only |

### Result table shape (screenshot-ready for the deck)

```
                             │ Threshold (best) │ Copilot
─────────────────────────────┼──────────────────┼─────────
 LOUD    detection rate      │       —          │    —
 SILENT  detection rate      │       —          │    —
 Median TTD (silent)         │       —          │    —
 Culprit accuracy            │       —          │    —
 False positives on job_2    │       —          │    —
 Fault class accuracy        │      N/A         │    —
```

Numbers filled from `make bench`. **Report them even when unflattering.**

---

## 7. Harness architecture

```
labels.py    derive + cross-check → list[IncidentLabel]
baseline.py  ThresholdBaseline with sweep → best operating point
harness.py   for each job: replay headless (max speed, no sleeping)
                 run copilot pipeline  → detections
                 run baseline at best  → detections
                 score both vs labels
             plus: job_2 false-positive count for both
report.py    render table (rich) + JSON
```

**Uses the same `detect/` code as the live path.** A benchmark that exercises different code
than the demo proves nothing about the demo.

Output: `bench/results/latest.json` conforming to `BenchmarkReport`.
Runtime target: **< 3 minutes** on Substrate A.

---

## 8. Reproducibility

| Requirement | Mechanism |
|---|---|
| Deterministic | fixed seed; temperature 0; no wall-clock dependence |
| Re-runnable from a clean clone | `make validate && make bench` |
| Config recorded | full resolved config embedded in the results JSON |
| Version recorded | git SHA + dataset checksums in the JSON |
| Third-party verifiable | dataset is public; method is published in this doc |

**Anyone at the summit can reproduce our numbers from the public dataset.** That is a rare
claim in a hackathon and worth stating explicitly on the metrics slide.

---

## 9. Failure cases

| Failure | Meaning | Response |
|---|---|---|
| Baseline detects w0 at some threshold | **the core claim is false** | stop; reassess the entire project |
| We detect on job_2 | calibration wrong | recalibrate before building further |
| We miss w0 | correction overshot | lower `straggler_delta_pct` |
| Fewer than ~8 labelled episodes | corpus too small to report rates | report per-case results, not percentages |
| Substrate B has < 500 usable cohorts | attribution story collapses | drop to detection-only (`RISK_ANALYSIS.md` R-01) |

---

## 10. Presentation of results

**Do:** show the split by class · concede LOUD to the baseline · lead with the false-positive
row · state the sample size honestly · volunteer the circularity objection.

**Do not:** aggregate the classes into one flattering number · hide the sample size · claim
hand-annotated labels · present percentages over fewer than ~10 cases.

**If the corpus ends up small, report per-case results rather than percentages.**
*"Three of three silent stragglers detected, zero false positives on the control"* is honest and
strong. *"100 % detection rate"* over three cases is neither.

---

## 11. Future work

- Inject synthetic degradation into `job_2` at known onsets → unlimited labelled positives with
  a real noise floor (**strong candidate if the corpus proves too small**)
- Compare against a published method (Minder, ByteRobust) rather than only a threshold
- Cross-validate baseline windows to show sensitivity to the 10-window choice
- Precision/recall curves across `straggler_delta_pct`
