"""Ground-truth label derivation — T-12.

NO HAND-ANNOTATED LABELS EXIST in this dataset. Every label is DERIVED by the
published method below and cross-checked against the dataset authors' own
prose descriptions.

Never present these as hand-annotated incidents. That overclaim is the fastest
way to lose a room that knows this dataset.

TODO T-12: implement.
"""

from __future__ import annotations

import pandas as pd

from copilot.models import IncidentLabel

#: Published qualitative ground truth, from mini-batch-time/README.md.
#: Used ONLY to cross-check derived labels -- never to generate them. The
#: independence is what makes the cross-check meaningful evidence.
PUBLISHED = {
    "job_1": {"has_straggler": True, "note": "Straggler (worker 6) emerges in the middle"},
    "job_2": {"has_straggler": False, "note": "Stable variation; no clear straggler"},
    "job_3": {"has_straggler": True, "note": "Multiple stragglers"},
    "job_4": {"has_straggler": True, "note": "Multiple stragglers; may fluctuate"},
}

DERIVATION_METHOD = (
    "Per-worker divergence from cohort median over 120s windows. "
    "baseline_i = median divergence over the first 10 windows. "
    "SILENT: (divergence - baseline_i) > 5pp AND divergence > 8%, sustained "
    ">=3 consecutive windows; onset = first window of the run. "
    "LOUD: any sample > 1.5x cohort median; onset = that sample."
)


def derive_labels(job_id: str, df: pd.DataFrame) -> list[IncidentLabel]:
    """Derive labels for one job.

    Sets on every label:
      derived = True
      derivation_method = DERIVATION_METHOD
      agrees_with_published = cross-check result (None if README is silent)

    CROSS-CHECK
      - job_2 derives a label       -> agrees_with_published = False. LOG IT.
      - job_1/3/4 derive none       -> agrees_with_published = False. LOG IT.
      - otherwise                   -> True

    DISAGREEMENTS ARE LOGGED, NEVER SILENTLY DROPPED. A disagreement is
    information about our method, and hiding it is the same dishonesty we
    accuse threshold alerting of.
    """
    raise NotImplementedError("T-12")


def cross_check_report(labels: list[IncidentLabel]) -> dict:
    """Summary of agreement with the published descriptions.

    Goes into the benchmark JSON and onto the metrics slide. Being able to say
    "our derived labels agree with the dataset authors on N of M jobs" is the
    answer to the circularity objection (BENCHMARK_DESIGN.md section 4).
    """
    raise NotImplementedError("T-12")
