"""Data contract tests.

These are cheap and they catch the specific failure where two modules drift into
incompatible assumptions about the same shape.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from copilot.models import (
    Anomaly,
    AnomalyClass,
    Envelope,
    EventType,
    FaultClass,
    IncidentLabel,
    Metric,
    Severity,
    TelemetrySample,
    Window,
)


def make_anomaly(**overrides: object) -> Anomaly:
    kwargs: dict = {
        "anomaly_id": "a1",
        "detected_ts": 1.0,
        "detector": "persistence",
        "anomaly_class": AnomalyClass.SILENT,
        "job_id": "job_1",
        "metric": Metric.ITERATION_TIME_NORM,
        "score": 0.5,
        "severity": Severity.WARNING,
        "summary": "x",
    }
    kwargs.update(overrides)
    return Anomaly(**kwargs)


def test_telemetry_sample_is_frozen() -> None:
    """Samples are immutable. A detector that mutates its input creates bugs that
    only appear under overlapping windows -- i.e. only in the demo."""
    s = TelemetrySample(
        ts=1.0, node_id="gpu-0001", job_id="job-1", metric=Metric.GPU_UTIL_PCT, value=95.0
    )
    with pytest.raises(ValidationError):
        s.value = 50.0  # type: ignore[misc]


def test_anomaly_score_bounds_are_enforced() -> None:
    """Catch the specific bounds violation, not `Exception`.

    A bare `pytest.raises(Exception)` here used to pass because the test
    referenced a Metric member that does not exist -- the AttributeError
    satisfied the assertion and the bounds check was never exercised.
    """
    with pytest.raises(ValidationError):
        make_anomaly(score=1.5)
    with pytest.raises(ValidationError):
        make_anomaly(score=-0.1)

    assert make_anomaly(score=0.0).score == 0.0
    assert make_anomaly(score=1.0).score == 1.0


def test_every_metric_member_referenced_by_tests_exists() -> None:
    """The enum is the contract. Referencing a member that does not exist is how
    the bounds test above silently stopped testing anything."""
    assert Metric.ITERATION_TIME_NORM.value == "iteration_time_norm"
    assert not hasattr(Metric, "ITERATION_TIME_MS")


def test_anomaly_carries_its_class() -> None:
    """The benchmark splits its scores on this field, so the detector must set
    it at emission time rather than have it inferred later."""
    with pytest.raises(ValidationError):
        Anomaly(
            anomaly_id="a1",
            detected_ts=1.0,
            detector="persistence",
            job_id="job_1",
            metric=Metric.ITERATION_TIME_NORM,
            score=0.5,
            severity=Severity.WARNING,
            summary="x",
        )  # type: ignore[call-arg]

    assert make_anomaly(anomaly_class=AnomalyClass.LOUD).anomaly_class is AnomalyClass.LOUD


def test_anomaly_does_not_claim_a_root_cause() -> None:
    """An Anomaly says 'something is off here'. Naming the cause is the agent's
    job, and conflating the two is how a statistical detector starts making
    claims it cannot support."""
    assert "fault_class" not in Anomaly.model_fields


def test_window_ranks_excludes_none() -> None:
    samples = [
        TelemetrySample(
            ts=1.0,
            node_id="n0",
            rank=0,
            job_id="job_1",
            metric=Metric.ITERATION_TIME_NORM,
            value=1.0,
        ),
        TelemetrySample(
            ts=1.0,
            node_id="n1",
            rank=None,
            job_id="job_1",
            metric=Metric.ITERATION_TIME_NORM,
            value=1.0,
        ),
    ]
    window = Window(start_ts=0.0, end_ts=120.0, job_id="job_1", samples=samples)

    assert window.ranks() == {0}
    assert window.duration_s == pytest.approx(120.0)


def test_window_by_metric_filters() -> None:
    samples = [
        TelemetrySample(
            ts=1.0,
            node_id="n0",
            rank=0,
            job_id="job_1",
            metric=Metric.ITERATION_TIME_NORM,
            value=1.0,
        ),
        TelemetrySample(
            ts=1.0,
            node_id="n0",
            rank=0,
            job_id="job_1",
            metric=Metric.GPU_UTIL_PCT,
            value=90.0,
        ),
    ]
    window = Window(start_ts=0.0, end_ts=120.0, job_id="job_1", samples=samples)

    assert len(window.by_metric(Metric.ITERATION_TIME_NORM)) == 1


def test_incident_label_requires_derived_and_method() -> None:
    """MANDATORY, no default. This dataset has no hand-annotated incidents, and
    nothing downstream may present derived labels as if it did."""
    with pytest.raises(ValidationError):
        IncidentLabel(
            incident_id="i1",
            source="minibatch:job_1",
            onset_ts=600.0,
            detect_deadline_ts=1200.0,
            anomaly_class=AnomalyClass.SILENT,
            fault_class=FaultClass.SILENT_STRAGGLER,
            derivation_method="divergence delta > 5pp sustained 3 windows",
        )  # type: ignore[call-arg]

    label = IncidentLabel(
        incident_id="i1",
        source="minibatch:job_1",
        onset_ts=600.0,
        detect_deadline_ts=1200.0,
        anomaly_class=AnomalyClass.SILENT,
        fault_class=FaultClass.SILENT_STRAGGLER,
        derived=True,
        derivation_method="divergence delta > 5pp sustained 3 windows",
    )
    assert label.derived is True


def test_envelope_roundtrips() -> None:
    """The console parses these. Serialization must be stable."""
    env = Envelope(type=EventType.ANOMALY, ts=1.0, payload={"rank": 0, "score": 0.66})

    assert Envelope.model_validate_json(env.model_dump_json()) == env
    assert env.model_dump()["type"] == "anomaly"
