"""Ground-truth label derivation — T-12.

NO HAND-ANNOTATED LABELS EXIST in this dataset. Every label is DERIVED by the
published method below and cross-checked against the dataset authors' own
prose descriptions.

Never present these as hand-annotated incidents. That overclaim is the fastest
way to lose a room that knows this dataset.

THE CIRCULARITY OBJECTION, STATED BEFORE ANYONE ELSE RAISES IT
--------------------------------------------------------------
We derive labels with the same algorithm we then evaluate. That is circular, and
our own detection rate against these labels is therefore ~100% by construction
and means nothing on its own. Three things carry the weight instead:

  1. The README cross-check is INDEPENDENT. The dataset authors identified
     stragglers in jobs 1, 3 and 4 and none in job 2, without our algorithm.
     Agreement with an outside source is real evidence; `agrees_with_published`
     records it per label.
  2. The baseline is scored on the SAME labels, so circularity inflates both
     systems equally. The GAP between them is the result, not either number.
  3. job_2 is a pure negative control: counting detections on a job the authors
     call clean involves no label derivation at all.

See BENCHMARK_DESIGN.md section 4.
"""

from __future__ import annotations

import structlog

from copilot.config import Settings, get_settings
from copilot.detect.pipeline import DetectorPipeline
from copilot.models import AnomalyClass, FaultClass, IncidentLabel
from copilot.replay.adapters.minibatch import MiniBatchAdapter

log = structlog.get_logger(__name__)

#: Published qualitative ground truth, from mini-batch-time/README.md.
#: Used ONLY to cross-check derived labels -- never to generate them. The
#: independence is what makes the cross-check meaningful evidence.
PUBLISHED = {
    "job_1": {"has_straggler": True, "note": "Straggler (worker 6) emerges in the middle"},
    "job_2": {"has_straggler": False, "note": "Stable variation; no clear straggler"},
    "job_3": {"has_straggler": True, "note": "Multiple stragglers"},
    "job_4": {"has_straggler": True, "note": "Multiple stragglers; may fluctuate"},
}


def derivation_method(settings: Settings | None = None) -> str:
    """The method string, BUILT FROM CONFIG rather than typed out.

    A hardcoded copy of these numbers is exactly how the Phase 0 gate came to
    claim a 10-window baseline while the detector used 5 (D-24). A label that
    misstates how it was produced is worse than no label, because it still looks
    reproducible.
    """
    s = settings or get_settings()
    return (
        f"Per-worker divergence from cohort median over non-overlapping "
        f"{s.window_size_s:.0f}s windows. "
        f"baseline_i = median divergence over the first "
        f"{s.straggler_baseline_windows} windows. "
        f"SILENT: (divergence - baseline_i) > {s.straggler_delta_pct}pp AND "
        f"divergence > {s.straggler_min_divergence_pct}%, sustained >= "
        f"{s.straggler_persistence_windows} consecutive windows; "
        f"onset = first window of the run. "
        f"LOUD: any sample > {s.loud_transient_multiplier}x cohort median; "
        f"onset = first such sample."
    )


def derive_labels(job_id: str, settings: Settings | None = None) -> list[IncidentLabel]:
    """Derive labels for one job by running the detection pipeline over it.

    Sets on every label:
      derived               = True (always -- no hand annotation exists)
      derivation_method     = derivation_method()
      agrees_with_published = cross-check result, None if the README is silent

    DISAGREEMENTS ARE LOGGED, NEVER SILENTLY DROPPED. A disagreement is
    information about our method, and hiding it is the same dishonesty we accuse
    threshold alerting of.
    """
    s = settings or get_settings()
    adapter = MiniBatchAdapter(s.minibatch_dir, job_id)
    anomalies = DetectorPipeline(s).run(list(adapter.iter_samples()))

    published = PUBLISHED.get(job_id)
    expects_straggler = None if published is None else bool(published["has_straggler"])
    method = derivation_method(s)

    labels: list[IncidentLabel] = []
    for a in anomalies:
        if a.onset_ts is None:
            continue

        # A derived label on a job the authors call clean is a DISAGREEMENT with
        # the only independent source we have. Keep it, mark it, and log it.
        agrees: bool | None
        if published is None or expects_straggler is None:
            agrees = None
        else:
            agrees = expects_straggler
            if not expects_straggler:
                log.warning(
                    "labels.disagrees_with_published",
                    job_id=job_id,
                    rank=a.suspect_rank,
                    anomaly_class=a.anomaly_class.value,
                    onset_ts=a.onset_ts,
                    published_note=published["note"],
                    detail="derived a label on a job the dataset authors describe as clean",
                )

        labels.append(
            IncidentLabel(
                incident_id=(
                    f"{job_id}-w{a.suspect_rank}-{int(a.onset_ts)}-{a.anomaly_class.value}"
                ),
                source=f"minibatch:{job_id}",
                onset_ts=a.onset_ts,
                detect_deadline_ts=a.onset_ts + s.detect_deadline_s,
                anomaly_class=a.anomaly_class,
                # Substrate A supports exactly one fault class: a worker
                # diverging from its cohort. It has no machine, temperature or
                # co-location column, so anything more specific would be
                # invention. anomaly_class carries HOW it presented.
                fault_class=FaultClass.SILENT_STRAGGLER,
                culprit_rank=a.suspect_rank,
                # No machine or device attribution exists on Substrate A, and
                # there is no join key to Substrate B (SYSTEM_DESIGN section 2).
                culprit_node=None,
                culprit_device=None,
                derived=True,
                derivation_method=method,
                agrees_with_published=agrees,
            )
        )

    return labels


def derive_all(
    jobs: tuple[str, ...] = ("job_1", "job_2", "job_3", "job_4"),
    settings: Settings | None = None,
) -> list[IncidentLabel]:
    """Labels for the whole Substrate A corpus."""
    labels: list[IncidentLabel] = []
    for job in jobs:
        labels.extend(derive_labels(job, settings))
    return labels


def cross_check_report(labels: list[IncidentLabel]) -> dict:
    """Summary of agreement with the published descriptions.

    Goes into the benchmark JSON and onto the metrics slide. Being able to say
    "our derived labels agree with the dataset authors on N of M jobs" is the
    answer to the circularity objection (BENCHMARK_DESIGN.md section 4).
    """
    by_job: dict[str, list[IncidentLabel]] = {}
    for label in labels:
        by_job.setdefault(label.source.split(":", 1)[-1], []).append(label)

    per_job: dict[str, dict] = {}
    agreements = 0
    disagreements: list[str] = []

    for job, published in PUBLISHED.items():
        found = by_job.get(job, [])
        expected = bool(published["has_straggler"])
        agrees = (len(found) > 0) == expected
        if agrees:
            agreements += 1
        else:
            disagreements.append(
                f"{job}: README says has_straggler={expected}, we derived {len(found)} label(s)"
            )
        per_job[job] = {
            "published_expects_straggler": expected,
            "published_note": published["note"],
            "labels_derived": len(found),
            "silent": sum(1 for x in found if x.anomaly_class == AnomalyClass.SILENT),
            "loud": sum(1 for x in found if x.anomaly_class == AnomalyClass.LOUD),
            "ranks": sorted({x.culprit_rank for x in found if x.culprit_rank is not None}),
            "agrees_with_published": agrees,
        }

    return {
        "jobs_checked": len(PUBLISHED),
        "jobs_in_agreement": agreements,
        "disagreements": disagreements,
        "per_job": per_job,
        # Stated in the artifact so nobody has to infer it from the code.
        "circularity_note": (
            "Labels are derived by the SAME algorithm under evaluation, so our "
            "detection rate against them is ~100% by construction and is not "
            "evidence on its own. The evidence is (a) agreement with the dataset "
            "authors' independent prose, (b) the GAP against a baseline scored on "
            "these identical labels, and (c) job_2, a pure negative control that "
            "involves no label derivation at all."
        ),
    }
