"""FastAPI app.

TODO T-25: implement lifespan + wire routers.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from copilot import __version__, configure_logging
from copilot.config import get_settings

if TYPE_CHECKING:
    from collections.abc import AsyncIterator


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Open DuckDB on startup, close on shutdown. Store lives on app.state."""
    settings = get_settings()
    configure_logging(settings.log_level)
    # TODO T-25: app.state.store = Store(settings.db_path)
    yield
    # TODO T-25: app.state.store.close()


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
async def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


# TODO T-27: app.include_router(routes.router)
# TODO T-26: app.include_router(ws.router)
