"""Dump a run's envelope sequence to JSON for the console's render tests.

The console tests render the REAL App against these, so a payload-shape drift
between backend and console fails a test instead of failing on stage. That drift
is the most expensive bug available in this project: both sides look correct in
isolation, and you find out at 2am when nothing renders.

Regenerate after ANY change to an envelope payload:

    python scripts/dump_envelopes.py

Uses `pace=False`, so it takes about a second rather than replaying 2988s of
trace at 60x. The envelope SEQUENCE is identical either way -- only the sleeping
differs.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from copilot.config import get_settings
from copilot.orchestrator.providers import RecordedDiagnosisProvider
from copilot.orchestrator.run import RunOrchestrator
from copilot.store import Store

OUT = Path("console/src/__fixtures__")
JOBS = ("job_1", "job_2")

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")


async def dump(job: str) -> list[dict]:
    settings = get_settings()
    store = Store(":memory:")
    try:
        orchestrator = RunOrchestrator(
            store, settings, provider=RecordedDiagnosisProvider()
        )
        return [
            envelope.model_dump(mode="json")
            async for envelope in orchestrator.run(job, speed=60.0, pace=False)
        ]
    finally:
        store.close()


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    for job in JOBS:
        envelopes = asyncio.run(dump(job))
        (OUT / f"{job}.json").write_text(json.dumps(envelopes), encoding="utf-8")
        kinds = sorted({e["type"] for e in envelopes})
        print(f"{job}: {len(envelopes)} envelopes -> {OUT / f'{job}.json'}")
        print(f"  types: {', '.join(kinds)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
