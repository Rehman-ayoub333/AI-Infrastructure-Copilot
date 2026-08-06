"""Graceful degradation when Substrate B has not been built.

The Parquet conversion and the ~95s attribution build both land in gitignored
`data/`, so a CLEAN CLONE HAS NEITHER. The demo has to run on a machine that has
never built them (SYSTEM_DESIGN section 9: every failure degrades to a
still-demoable state, nothing raises to the terminal).

These tests deliberately do NOT need the real data -- they are about what happens
when it is absent, which is the state a judge's laptop is in.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from copilot.attribution.context import attribution_ready
from copilot.config import Settings
from copilot.replay.adapters.pai import parquet_ready


@pytest.fixture
def empty_settings(tmp_path: Path) -> Settings:
    """A clone that has never run `make attribution`."""
    return Settings(
        data_dir=tmp_path / "data",
        db_path=tmp_path / "data" / "copilot.duckdb",
        clusterdata_dir=tmp_path / "no-trace",
    )


def test_attribution_ready_is_false_without_data(empty_settings: Settings) -> None:
    assert attribution_ready(empty_settings) is False


def test_parquet_ready_is_false_without_data(empty_settings: Settings) -> None:
    assert parquet_ready(empty_settings) is False


def test_attribution_ready_does_not_raise(empty_settings: Settings) -> None:
    """It is asked on the demo path. If it raised, the check meant to prevent a
    crash would itself be the crash."""
    attribution_ready(empty_settings)
    attribution_ready(empty_settings)  # and is safe to call repeatedly


def test_attribution_ready_false_when_parquet_exists_but_table_does_not(
    tmp_path: Path,
) -> None:
    """The half-built state: conversion ran, materialisation did not. Treating
    that as ready would let the agent query a table that is not there."""
    parquet = tmp_path / "data" / "parquet"
    parquet.mkdir(parents=True)
    for table in (
        "pai_task_table",
        "pai_instance_table",
        "pai_sensor_table",
        "pai_machine_metric",
        "pai_machine_spec",
    ):
        (parquet / f"{table}.parquet").write_bytes(b"")

    settings = Settings(
        data_dir=tmp_path / "data",
        db_path=tmp_path / "data" / "copilot.duckdb",
        clusterdata_dir=tmp_path / "no-trace",
    )

    assert parquet_ready(settings) is True
    assert attribution_ready(settings) is False


def test_detection_path_is_independent_of_substrate_b() -> None:
    """Detection, the benchmark and the four acceptance cases must not import or
    require anything from Substrate B. Attribution is an ENHANCEMENT; if it were
    load-bearing, a clean clone could not demo at all."""
    import copilot.bench.harness
    import copilot.detect.pipeline
    import copilot.replay.cli

    for module in (copilot.detect.pipeline, copilot.replay.cli, copilot.bench.harness):
        source = Path(module.__file__ or "").read_text(encoding="utf-8")
        assert "attribution" not in source.lower(), (
            f"{module.__name__} references attribution -- detection must stay "
            "runnable on a clone that never built Substrate B"
        )
