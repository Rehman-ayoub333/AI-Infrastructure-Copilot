"""Record ONE live agent run to a replayable fixture.

Why this exists: the demo must work with zero network access (CLAUDE.md rule 5),
and the agent is the only network dependency. The fallback path covers a total
outage, but a fallback diagnosis is a template -- it is not the thing we want to
show. So we record one real run, with its real evidence chain and real timings,
and the demo replays it byte for byte.

THE DECK MUST SAY IT IS A RECORDED RUN. A recording presented as live is a lie
about the one thing this project is actually about. Presented honestly it is
just what every demo does, and the live path is still there behind `--live`.

    python scripts/record_agent_run.py            # live call, writes the fixture
    python scripts/record_agent_run.py --dry-run  # no API call, prints the anomaly

The recorded envelope also carries the resolved detection config and the
tool-call budget in force, because a fixture nobody can trace back to the
settings that produced it is not evidence either (M-02).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from copilot.agent.diagnose import diagnose
from copilot.config import get_settings, resolved_detection_config
from copilot.detect.pipeline import DetectorPipeline
from copilot.models import Anomaly, AnomalyClass, TelemetrySample
from copilot.replay.adapters.minibatch import MiniBatchAdapter
from copilot.store import Store

DEFAULT_OUT = Path("demo/recorded_run_job_1_worker_0.json")

# The model writes arrows and dashes. On a Windows console that is cp1252, and
# printing one raised UnicodeEncodeError AFTER a successful paid API call --
# losing the run we had just bought. Never let presentation kill the payload.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")


def hero_anomaly(job: str, rank: int) -> tuple[Anomaly, list[TelemetrySample]]:
    settings = get_settings()
    samples = list(MiniBatchAdapter(settings.minibatch_dir, job).iter_samples())
    anomalies = DetectorPipeline(settings).run(samples)
    hits = [
        a for a in anomalies if a.suspect_rank == rank and a.anomaly_class == AnomalyClass.SILENT
    ]
    if not hits:
        raise SystemExit(f"no SILENT anomaly for {job} rank {rank} -- nothing to record")
    return hits[0], samples


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job", default="job_1")
    parser.add_argument("--rank", type=int, default=0)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--dry-run", action="store_true", help="no API call")
    args = parser.parse_args()

    settings = get_settings()
    anomaly, samples = hero_anomaly(args.job, args.rank)

    print(f"anomaly     {anomaly.anomaly_id}")
    print(f"  class     {anomaly.anomaly_class.value}")
    print(f"  rank      {anomaly.suspect_rank}")
    print(f"  onset     t={anomaly.onset_ts:.0f}s  detected t={anomaly.detected_ts:.0f}s")
    print(f"  context   {anomaly.context}")

    if args.dry_run:
        return 0

    if not settings.use_llm:
        print(
            "\nANTHROPIC_API_KEY not set (or agent disabled) -- refusing to record a",
            file=sys.stderr,
        )
        print("fallback run as if it were a model run. Nothing written.", file=sys.stderr)
        return 2

    store = Store(":memory:")
    try:
        store.insert_samples(samples)
        started = time.perf_counter()
        diagnosis = diagnose(anomaly, store, settings)
        elapsed = time.perf_counter() - started
    finally:
        store.close()

    # WRITE BEFORE PRINTING. The run has already been paid for by this point;
    # nothing cosmetic may be allowed to lose it.
    if diagnosis.used_fallback:
        written = None
    else:
        envelope = {
            "recorded_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "recorded_run": True,
            # The artifact carries its own provenance. A fixture that does not say
            # it was selected invites the assumption that it was the only run.
            "provenance_doc": "demo/RECORDED_RUN.md",
            "model": settings.agent_model,
            "agent_max_tool_calls": settings.agent_max_tool_calls,
            "detection_config": resolved_detection_config(settings),
            "elapsed_s": round(elapsed, 2),
            "job_id": args.job,
            "anomaly": anomaly.model_dump(mode="json"),
            "diagnosis": diagnosis.model_dump(mode="json"),
        }
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(envelope, indent=2) + "\n", encoding="utf-8")
        written = args.out

    print(f"\nfault_class {diagnosis.fault_class.value}")
    print(f"confidence  {diagnosis.confidence}")
    print(f"fallback    {diagnosis.used_fallback}")
    print(f"evidence    {len(diagnosis.evidence)} steps")
    print(f"elapsed     {elapsed:.2f}s  (budget: p95 < 30s)")
    for e in diagnosis.evidence:
        print(f"  {e.step}. {e.tool}({e.query}) -> {e.finding}")
    print(f"\nalternatives {diagnosis.alternatives_considered}")
    print(f"\nexplanation  {diagnosis.explanation}")

    if written is None:
        print(
            "\nFALLBACK PATH TAKEN -- not recorded. Fix the run, then re-record.", file=sys.stderr
        )
        return 3
    print(f"\nwrote {written}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
