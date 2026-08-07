"""API tests.

TODO T-28: implement.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from copilot.api.main import app


def test_health() -> None:
    with TestClient(app) as client:
        r = client.get("/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"


# The WebSocket envelope-ordering test lived here as `pytest.skip("T-28")` and
# is DELETED rather than left as a stub -- it counted as coverage for the demo's
# most load-bearing sequencing rule while asserting nothing. T-31 writes the real
# one, including GROUND_TRUTH landing after DIAGNOSIS.
