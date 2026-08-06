"""AI Infrastructure Copilot -- autonomous SRE agent for GPU training fleets."""

from __future__ import annotations

import logging
import sys

import structlog

__version__ = "0.1.0"


def configure_logging(level: str = "info") -> None:
    """JSON logs to stdout. Always log anomaly_id / diagnosis_id so a single
    incident is followable end to end."""
    logging.basicConfig(format="%(message)s", stream=sys.stdout, level=level.upper())
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            getattr(logging, level.upper(), logging.INFO)
        ),
        cache_logger_on_first_use=True,
    )
