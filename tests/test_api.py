"""API tests.

TODO T-28: implement.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from copilot.api.main import app


def test_health() -> None:
    with TestClient(app) as client:
        r = client.get("/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"


@pytest.mark.integration
def test_websocket_streams_a_scenario() -> None:
    """Smoke test: connect, run the shortest scenario, assert the envelope sequence
    arrives in order and GROUND_TRUTH lands AFTER DIAGNOSIS.

    That ordering is the demo beat -- the reveal only works if the answer comes
    before the confirmation. Worth a test so a refactor can't silently break it.
    """
    pytest.skip("T-28")
