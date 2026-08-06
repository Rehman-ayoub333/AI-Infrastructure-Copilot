"""Dataset adapters.

Each adapter absorbs one dataset's schema ugliness and emits normalized
TelemetrySample objects. Nothing downstream should ever know which dataset a
sample came from.

Contract: expose `iter_samples() -> Iterator[TelemetrySample]` and
`labels() -> list[IncidentLabel]`.

See docs/DATA_SOURCES.md for the metric vocabulary and known gotchas.
"""
