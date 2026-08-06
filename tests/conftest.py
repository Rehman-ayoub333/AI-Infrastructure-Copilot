"""Shared fixtures.

Testing philosophy for this repo:

  - `make test-fast` must stay under 10 seconds. Slower than that and it stops being
    run, and a test suite nobody runs is worse than none.
  - Tests that call a real LLM are marked @pytest.mark.llm and excluded from fast.
  - Tests that need the whole pipeline are marked @pytest.mark.integration.
  - For detectors, the assertion that matters most is that they DON'T fire on healthy
    data. False positives are what destroy an operator's trust, and a judge will
    absolutely ask about them.

Fixtures for phases not yet implemented call pytest.skip rather than raising. A
raising fixture reports as an ERROR, which is indistinguishable from a real
breakage in `make check` -- and a gate that is red for known reasons stops being
read.
"""

from __future__ import annotations

import numpy as np
import pytest

from copilot.config import Settings
from copilot.models import Metric, TelemetrySample, Window
from copilot.store import Store

#: The real cohort is 10 workers, not 64. Substrate A is four jobs of ten
#: workers each; a 64-rank fixture would be testing a fleet we do not have.
COHORT_SIZE = 10
#: ~12 samples per worker per 120s window, matching the real 10s cadence.
SAMPLES_PER_WINDOW = 12
SAMPLE_INTERVAL_S = 10.0
#: Cohort centre in the trace's normalised 0-1000 units (job_1 sits near 450).
BASE_VALUE = 450.0


@pytest.fixture
def settings() -> Settings:
    """Explicit Settings so tests never depend on a developer's .env."""
    return Settings()


@pytest.fixture
def store():
    """In-memory DuckDB. Fast, isolated, no cleanup needed."""
    s = Store(":memory:")
    yield s
    s.close()


def make_window(
    *,
    start_ts: float = 0.0,
    job_id: str = "job_test",
    offsets_pct: dict[int, float] | None = None,
    cohort_size: int = COHORT_SIZE,
    n_samples: int = SAMPLES_PER_WINDOW,
    jitter_pct: float = 1.0,
    seed: int = 1337,
    base: float = BASE_VALUE,
    flat_ranks: set[int] | None = None,
    spikes: dict[int, tuple[int, float]] | None = None,
) -> Window:
    """Build a Window with per-rank percentage offsets from the cohort centre.

    `spikes` maps rank -> (sample_index, multiplier) for single-sample transients.

    Deterministic under `seed` -- a flaky detector test is worse than no test,
    because it trains you to re-run rather than read.
    """
    rng = np.random.default_rng(seed)
    offsets_pct = offsets_pct or {}
    flat_ranks = flat_ranks or set()
    spikes = spikes or {}
    samples: list[TelemetrySample] = []

    for rank in range(cohort_size):
        centre = base * (1.0 + offsets_pct.get(rank, 0.0) / 100.0)
        for i in range(n_samples):
            if rank in flat_ranks:
                value = centre  # zero variance: a held value, not telemetry
            else:
                value = centre * (1.0 + rng.normal(0.0, jitter_pct / 100.0))
            if rank in spikes and spikes[rank][0] == i:
                value = base * spikes[rank][1]
            samples.append(
                TelemetrySample(
                    ts=start_ts + i * SAMPLE_INTERVAL_S,
                    node_id=f"{job_id}:rank-{rank}",
                    rank=rank,
                    job_id=job_id,
                    metric=Metric.ITERATION_TIME_NORM,
                    value=float(value),
                )
            )
    return Window(
        start_ts=start_ts,
        end_ts=start_ts + n_samples * SAMPLE_INTERVAL_S,
        job_id=job_id,
        samples=samples,
    )


@pytest.fixture
def healthy_window() -> Window:
    """Ten ranks, uniform iteration times with realistic jitter.

    Every detector must return [] for this. This is the most important fixture in
    the repo -- write it before you write the anomalous ones.
    """
    return make_window()


@pytest.fixture
def straggler_window() -> Window:
    """Same as healthy, except rank 0 is ~10% slower.

    10% is the measured job_1 worker 0 divergence: large enough for robust
    cross-rank statistics to find, small enough that no static threshold in
    400-900 isolates it (VALIDATION_REPORT.md section 6.5). That gap is the
    entire product, so the fixture encodes it precisely.
    """
    return make_window(offsets_pct={0: 10.0})


@pytest.fixture
def mock_llm(monkeypatch: pytest.MonkeyPatch):
    """Scripted LLM client for agent tests. Phase 4."""
    pytest.skip("T-22: agent not implemented until Phase 4")
