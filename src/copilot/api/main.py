"""FastAPI app — T-30.

Lifespan opens DuckDB, validates the environment, and refuses to start on a
missing dataset. Routes are registered here and nowhere else.

THE APP OBJECT HOLDS NO LOGIC. Everything it does lives in `orchestrator/` or
`startup.py`, both of which are callable without an HTTP client. A route that
computes something is a route whose behaviour can only be tested through a
socket, and at 2am that is the difference between a fix and a guess.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from copilot import __version__, configure_logging
from copilot.api import routes, startup, ws
from copilot.config import get_settings
from copilot.store import Store

if TYPE_CHECKING:
    from collections.abc import AsyncIterator


class DatasetMissingError(RuntimeError):
    """Raised at startup when the trace is absent. Deliberately fatal.

    Starting without data means the failure surfaces mid-demo, as an empty chart
    that looks like a bug in the detector rather than a missing checkout.
    """


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Open DuckDB on startup, close on shutdown. Store lives on app.state."""
    settings = get_settings()
    configure_logging(settings.log_level)

    report = startup.validate(settings)
    startup.log_report(report)
    app.state.startup_report = report
    if not report.ok:
        raise DatasetMissingError("Refusing to start:\n\n" + "\n\n".join(report.fatal) + "\n")

    app.state.store = Store(settings.db_path)
    app.state.settings = settings
    try:
        yield
    finally:
        app.state.store.close()


app = FastAPI(
    title="AI Infrastructure Copilot",
    version=__version__,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict[str, Any]:
    """Liveness plus what the app actually found on disk.

    Returns the warnings too. A green health check that hides "the agent has no
    key and everything will be a fallback" is a health check that lies.
    """
    report = getattr(app.state, "startup_report", None)
    return {
        "status": "ok",
        "version": __version__,
        "dataset_ok": report.ok if report else None,
        "warnings": list(report.warnings) if report else [],
    }


app.include_router(routes.router)
app.include_router(ws.router)
