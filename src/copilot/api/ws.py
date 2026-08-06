"""WebSocket streaming.

ONE socket. ONE envelope shape ({type, ts, payload}). The console switches on `type`.

Do not add a second socket or a second message format. Every hackathon project that
does this ends up with a frontend nobody can debug at 2am on the last night.

TODO T-26: implement.
"""

from __future__ import annotations

from fastapi import APIRouter, WebSocket

router = APIRouter()


@router.websocket("/ws/stream")
async def stream(ws: WebSocket) -> None:
    """Stream a scenario run to the console.

    Sequence:
      SCENARIO_START -> SAMPLE* -> ANOMALY -> DIAGNOSIS -> COST* -> RUNBOOK
                     -> GROUND_TRUTH -> SCENARIO_END

    Notes:
      - Batch SAMPLE events. At 60x replay with 64 GPUs you will produce thousands
        of samples per second; sending each individually will drown the browser.
        Aggregate per tick.
      - GROUND_TRUTH is sent LAST, after the diagnosis. That ordering is the demo
        beat -- the reveal only lands if the answer arrives before the confirmation.
      - On any exception, send an ERROR envelope and close cleanly. Never let the
        socket die silently mid-demo.
    """
    await ws.accept()
    raise NotImplementedError("T-26")
