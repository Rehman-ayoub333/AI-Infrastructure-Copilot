"""Store tests."""

from __future__ import annotations

import time

import pytest

from copilot.models import Metric, TelemetrySample
from copilot.store import Store


def sample(ts: float, rank: int, value: float, job_id: str = "job_1") -> TelemetrySample:
    return TelemetrySample(
        ts=ts,
        node_id=f"{job_id}:rank-{rank}",
        rank=rank,
        job_id=job_id,
        metric=Metric.ITERATION_TIME_NORM,
        value=value,
    )


def test_schema_created(store: Store) -> None:
    rows = store.raw("SELECT count(*) FROM samples")
    assert rows[0][0] == 0


def test_insert_and_query_roundtrip(store: Store) -> None:
    written = store.insert_samples([sample(1.0, 0, 450.0), sample(11.0, 1, 460.0)])
    assert written == 2

    window = store.samples_in_window("job_1", 0.0, 120.0)
    assert len(window.samples) == 2
    assert window.ranks() == {0, 1}
    assert window.samples[0].metric is Metric.ITERATION_TIME_NORM
    assert window.samples[0].value == pytest.approx(450.0)


def test_insert_empty_is_a_noop(store: Store) -> None:
    assert store.insert_samples([]) == 0


def test_bulk_insert_is_fast_enough(store: Store) -> None:
    """Insert 100k samples under a second. Row-at-a-time inserts will not keep up
    with 60x replay, and you would discover that during the demo rather than now.

    The fixture is built with `model_construct`, which skips pydantic validation.
    That is not a shortcut around the assertion -- validating 100k models cost
    ~2s, more than double the insert being measured, and charged it to a test
    named after the store. `insert_samples` reads attributes and cannot tell how
    the objects were made. Validation itself is covered by test_models.py.
    """
    samples = [
        TelemetrySample.model_construct(
            ts=float(i),
            node_id="job_1:rank-0",
            device_id=None,
            rank=i % 10,
            job_id="job_1",
            metric=Metric.ITERATION_TIME_NORM,
            value=450.0 + (i % 17),
        )
        for i in range(100_000)
    ]

    start = time.perf_counter()
    written = store.insert_samples(samples)
    elapsed = time.perf_counter() - start

    assert written == 100_000
    assert elapsed < 1.0, f"100k insert took {elapsed:.2f}s -- too slow for 60x replay"


def test_rank_cohort_stats_uses_median(store: Store) -> None:
    """Median, not mean -- the mean is dragged by the outlier we're hunting."""
    # Rank 0: 10, 10, 10, 1000. median 10, mean 257.5.
    store.insert_samples([sample(float(i), 0, v) for i, v in enumerate([10.0, 10.0, 10.0, 1000.0])])

    stats = store.rank_cohort_stats("job_1", Metric.ITERATION_TIME_NORM, 0.0, 120.0)

    assert stats[0]["median"] == pytest.approx(10.0)
    assert stats[0]["count"] == 4
    # The mean is available but must not be what anything decides on.
    assert stats[0]["mean"] == pytest.approx(257.5)
    assert stats[0]["median"] < stats[0]["mean"]


def test_rank_cohort_stats_reports_mad_and_variance(store: Store) -> None:
    """The detector needs variance to drop held-value series (job_2's padding)."""
    store.insert_samples([sample(float(i), 3, 500.0) for i in range(6)])

    stats = store.rank_cohort_stats("job_1", Metric.ITERATION_TIME_NORM, 0.0, 120.0)

    assert stats[3]["variance"] == pytest.approx(0.0)
    assert stats[3]["mad"] == pytest.approx(0.0)


def test_window_query_respects_bounds(store: Store) -> None:
    """HALF-OPEN [start, end). Windows tile the timeline, so a closed interval
    would put every boundary sample in two windows and double-count it in both
    cohort medians."""
    store.insert_samples([sample(t, 0, 450.0) for t in (0.0, 119.0, 120.0, 121.0)])

    first = store.samples_in_window("job_1", 0.0, 120.0)
    second = store.samples_in_window("job_1", 120.0, 240.0)

    assert [s.ts for s in first.samples] == [0.0, 119.0]
    assert [s.ts for s in second.samples] == [120.0, 121.0]
    assert not {s.ts for s in first.samples} & {s.ts for s in second.samples}


def test_window_query_isolates_jobs(store: Store) -> None:
    """A baseline leaking across jobs would invalidate the negative control."""
    store.insert_samples([sample(1.0, 0, 450.0, "job_1"), sample(1.0, 0, 900.0, "job_2")])

    assert len(store.samples_in_window("job_1", 0.0, 120.0).samples) == 1
    assert len(store.samples_in_window("job_2", 0.0, 120.0).samples) == 1


def test_metric_series_filters_by_rank(store: Store) -> None:
    store.insert_samples([sample(1.0, 0, 450.0), sample(2.0, 1, 460.0), sample(3.0, 0, 470.0)])

    series = store.metric_series("job_1", Metric.ITERATION_TIME_NORM, 0.0, 120.0, rank=0)

    assert series == [(1.0, 450.0), (3.0, 470.0)]
