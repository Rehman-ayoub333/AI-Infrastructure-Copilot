"""AI Infrastructure Copilot -- autonomous SRE agent for GPU training fleets."""

from __future__ import annotations

import contextlib
import logging
import sys
from typing import TYPE_CHECKING

import structlog

if TYPE_CHECKING:
    from typing import TextIO

__version__ = "0.1.0"


def use_utf8_stdout() -> None:
    """Force UTF-8 on stdout/stderr. Call it first in every CLI entrypoint.

    MEASURED FAILURE, not a precaution. `python -m copilot.bench.report` died
    with

        UnicodeEncodeError: 'charmap' codec can't encode character '\\u2502'

    on a stock Windows console, because cp1252 cannot render the box-drawing
    characters the benchmark table is built from. That is a traceback on the one
    artefact that is supposed to be screenshotted straight into the deck, and it
    appears only on the machine the demo is given from.

    `errors="replace"` rather than a hard failure: a mangled glyph on a terminal
    that genuinely cannot do UTF-8 is a cosmetic problem. A traceback is not.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:  # pragma: no cover - stream replaced by a test
            continue
        with contextlib.suppress(OSError, ValueError):  # closed or detached stream
            reconfigure(encoding="utf-8", errors="replace")


def configure_logging(level: str = "info", stream: TextIO | None = None) -> None:
    """JSON logs to `stream` (stdout by default). Always log anomaly_id /
    diagnosis_id so a single incident is followable end to end.

    `stream` exists for `make demo`, which sends logs to STDERR. Every log line
    carries an ISO timestamp, so leaving them on stdout would make the demo's
    output differ on every run and destroy the determinism check the demo is
    there to provide (D-01). Logs are diagnostics; the narration is the artefact.
    Separating them costs one argument.

    Note the explicit `logger_factory`: structlog's default PrintLogger writes to
    stdout regardless of what `logging.basicConfig` was told, so setting only the
    stdlib stream would have silently left the JSON on stdout.
    """
    target = stream if stream is not None else sys.stdout
    logging.basicConfig(format="%(message)s", stream=target, level=level.upper())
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
        logger_factory=structlog.PrintLoggerFactory(file=target),
        cache_logger_on_first_use=True,
    )
