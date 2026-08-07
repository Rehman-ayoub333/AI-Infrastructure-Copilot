"""WebSocket streaming — T-32.

ONE socket. ONE envelope shape ({type, ts, payload}). The console switches on `type`.

Do not add a second socket or a second message format. Every hackathon project that
does this ends up with a frontend nobody can debug at 2am on the last night.

THIS MODULE TRANSPORTS. IT DOES NOT DECIDE.

Sequencing, batching and windowing all live in `orchestrator/run.py`, so what
`tests/test_api.py` asserts by iterating the orchestrator is exactly what the
socket sends. If batching lived here, the tested path and the demoed path would
be different code and the ordering guarantee would be worth nothing.
"""

from __future__ import annotations

import structlog
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from copilot.models import Envelope, EventType
from copilot.orchestrator.run import RunActiveError, RunOrchestrator

router = APIRouter()
log = structlog.get_logger(__name__)

#: SAMPLE envelopes we may drop before giving up on keeping pace. The chart is a
#: rolling window and tolerates gaps; nothing else here does.
DROPPABLE = frozenset({EventType.SAMPLE})


@router.websocket("/ws/stream")
async def stream(ws: WebSocket) -> None:
    """Stream a scenario run to the console.

      SCENARIO_START -> PHASE* -> SAMPLE* -> ANOMALY -> DIAGNOSIS
                     -> COST -> RUNBOOK -> GROUND_TRUTH -> SCENARIO_END

    The client opens the socket and sends `{"job": "job_1", "speed": 60}`.
    """
    await ws.accept()
    app = ws.app

    try:
        request = await ws.receive_json()
    except (WebSocketDisconnect, ValueError):
        await ws.close()
        return

    job_id = str(request.get("job", "job_1"))
    speed = float(request.get("speed", app.state.settings.replay_speed))
    mode = str(request.get("diagnosis", "auto"))

    from copilot.orchestrator.providers import build_provider

    orchestrator = RunOrchestrator(
        app.state.store,
        app.state.settings,
        provider=build_provider(mode, app.state.settings),
    )

    try:
        async for envelope in orchestrator.run(job_id, speed=speed):
            await _send(ws, envelope)
    except RunActiveError as e:
        await _send(
            ws,
            Envelope(
                type=EventType.ERROR,
                ts=0.0,
                payload={"message": str(e), "recoverable": True},
            ),
        )
    except WebSocketDisconnect:
        # The operator closed the tab. Not an error, and not worth a traceback.
        log.info("ws.client_disconnected", job=job_id)
        await orchestrator.stop()
        return
    except Exception as e:
        # Never let the socket die silently mid-demo. An ERROR envelope followed
        # by a clean close is something the console can render; a dropped
        # connection is indistinguishable from the venue wifi.
        log.error("ws.failed", error=f"{type(e).__name__}: {e}")
        await _send(
            ws,
            Envelope(
                type=EventType.ERROR,
                ts=0.0,
                payload={"message": f"{type(e).__name__}: {e}", "recoverable": False},
            ),
        )

    await ws.close()


async def _send(ws: WebSocket, envelope: Envelope) -> None:
    """Send one envelope, dropping only SAMPLE under backpressure.

    A send that fails on a SAMPLE means the client is behind; the chart is a
    300-point rolling window and a missing tick is invisible. A send that fails
    on anything else is a lost demo beat -- ANOMALY, DIAGNOSIS, RUNBOOK and
    GROUND_TRUTH each appear exactly once in a run, and a dropped one leaves a
    panel permanently blank with nothing to retry.
    """
    try:
        await ws.send_json(envelope.model_dump(mode="json"))
    except (WebSocketDisconnect, RuntimeError):
        if envelope.type in DROPPABLE:
            log.debug("ws.dropped_sample", ts=envelope.ts)
            return
        raise
