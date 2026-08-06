"""Tier A adapter — mini-batch-time. THE detection substrate.

Small (<10 MB), real, cohort-structured, with published straggler ground truth.
Build this first; everything in Phase 3 depends on it.

MEASURED FACTS (confirmed by direct read, docs/VALIDATION.md section 1):
  - job_1_norm.csv has exactly 3000 rows = 10 workers x 300 timestamps
  - `time` is WALL-CLOCK SECONDS, spanning 1 -> 2988 (confirmed from the x-axis
    label of figures/job1.png). NOT an iteration index -- see D-19.
  - sample interval ~10 s
  - THESE FILES HAVE A HEADER ROW. The main trace does not. Do not share a
    loader between them.

TODO T-06: implement.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

import pandas as pd
from pydantic import BaseModel

from copilot.models import IncidentLabel, Metric, TelemetrySample

if TYPE_CHECKING:
    from collections.abc import Iterator

COLUMNS = ["idx", "worker", "gpu", "time", "batch_time_norm"]

#: Published qualitative ground truth from mini-batch-time/README.md, plus what
#: we measured ourselves. Used by bench/labels.py to cross-check derived labels.
#:
#: `expected_silent` / `expected_loud` are None where the README describes a job
#: only qualitatively -- None means UNLABELLED, which is different from [] and
#: must not be collapsed into it. job_2's [] is a real claim: zero anomalies.
PUBLISHED_GROUND_TRUTH: dict[str, dict[str, Any]] = {
    "job_1": {
        "readme": "Straggler (worker 6) emerges in the middle of the training.",
        "measured": (
            "TWO anomalies. worker 6 = LOUD transient, >2x cohort median for "
            "~150 s around t~1800-1950 -- any static threshold catches it. "
            "worker 0 = SILENT straggler, ~+10% from t~1000 to end of run, "
            "undocumented, and NOT separable by any static threshold. "
            "worker 0 is the demo hero -- see D-21."
        ),
        "expected_silent": [0],
        "expected_loud": [6],
    },
    "job_2": {
        "readme": "Variation stable; different workers have different mini-batch times.",
        "measured": (
            "NEGATIVE CONTROL. Note the baseline spread here is much wider than "
            "job_1 (observed 689-910 at t=1, ~26% min-to-max). Any detection is a "
            "false positive -- and this job is the reason the divergence floor "
            "must be calibrated, not guessed."
        ),
        "expected_silent": [],
        "expected_loud": [],
    },
    "job_3": {"readme": "There could be multiple stragglers.", "expected_silent": None},
    "job_4": {
        "readme": "Multiple stragglers. Mini-batch time may fluctuate.",
        "expected_silent": None,
    },
}


class CohortProfile(BaseModel):
    """What the file actually contained. Recorded, not asserted.

    D-23: three of the four jobs are RAGGED. An adapter that asserts a fixed
    cohort of 10 raises on job_2 -- the negative control, the one job we most
    need to run. So we measure the shape and hand it downstream; the detector
    abstains per-window on thin cohorts (M-05 step 3).
    """

    job: str
    n_samples: int
    n_workers: int
    n_timestamps: int
    ts_min: float
    ts_max: float
    is_ragged: bool
    min_cohort_size: int
    max_cohort_size: int


class MiniBatchAdapter:
    def __init__(self, data_dir: Path, job: str = "job_1") -> None:
        self.data_dir = data_dir
        self.job = job
        self._profile: CohortProfile | None = None

    @property
    def path(self) -> Path:
        return self.data_dir / f"{self.job}_norm.csv"

    def _read(self) -> pd.DataFrame:
        """These files HAVE a header row. The Substrate B main trace does not --
        never share a loader between them (M-04)."""
        if not self.path.exists():
            raise FileNotFoundError(
                f"Substrate A file not found: {self.path}. Expected the cluster trace at "
                f"COPILOT_CLUSTERDATA_DIR (currently resolving to {self.data_dir})."
            )
        df = pd.read_csv(self.path)
        if len(df.columns) != len(COLUMNS):
            raise ValueError(
                f"{self.path}: expected {len(COLUMNS)} columns {COLUMNS}, got {list(df.columns)}"
            )
        df.columns = COLUMNS
        return df.sort_values(["time", "worker"], kind="stable").reset_index(drop=True)

    def profile(self) -> CohortProfile:
        """Measure the file's shape. Cached."""
        if self._profile is None:
            df = self._read()
            per_ts = df.groupby("time")["worker"].nunique()
            self._profile = CohortProfile(
                job=self.job,
                n_samples=len(df),
                n_workers=int(df["worker"].nunique()),
                n_timestamps=int(df["time"].nunique()),
                ts_min=float(df["time"].min()),
                ts_max=float(df["time"].max()),
                is_ragged=bool(per_ts.nunique() > 1),
                min_cohort_size=int(per_ts.min()),
                max_cohort_size=int(per_ts.max()),
            )
        return self._profile

    def iter_samples(self) -> Iterator[TelemetrySample]:
        """Melt to TelemetrySample, ordered by (ts, rank).

          ts     = time            (SECONDS -- wall clock, not an iteration
                                    index. See D-19.)
          rank   = worker          (0-9)
          metric = ITERATION_TIME_NORM
          value  = batch_time_norm (normalised 0-1000 -- ratios and CoV are
                                    valid, absolute durations are NOT)
          job_id = self.job

        WHAT WE ASSERT: per-timestamp cohort size >= 1, and time non-decreasing.
        WHAT WE DO NOT ASSERT: a fixed cohort of 10, or an identical timestamp
        set per worker. Both are false on job_2 (D-23), and asserting them would
        crash on the negative control.
        """
        df = self._read()

        if df.empty:
            raise ValueError(f"{self.path}: no rows")
        if not df["time"].is_monotonic_increasing:
            raise ValueError(f"{self.path}: `time` is not non-decreasing after sort")

        job = self.job
        for ts, worker, value in zip(
            df["time"].to_numpy(),
            df["worker"].to_numpy(),
            df["batch_time_norm"].to_numpy(),
            strict=True,
        ):
            rank = int(worker)
            yield TelemetrySample(
                ts=float(ts),
                # Substrate A has NO machine column. This id identifies a RANK,
                # not a host -- it must never be joined to Substrate B machines
                # (SYSTEM_DESIGN.md section 2: there is no join key).
                node_id=f"{job}:rank-{rank}",
                device_id=None,
                rank=rank,
                job_id=job,
                metric=Metric.ITERATION_TIME_NORM,
                value=float(value),
            )

    def labels(self) -> list[IncidentLabel]:
        """Derived labels. See bench/labels.py for the method.

        Every label MUST carry derived=True and derivation_method. These are
        derived from published qualitative ground truth by a stated method --
        never present them as hand-annotated incidents.
        """
        raise NotImplementedError("T-12: bench/labels.py owns label derivation")
