"""Headless replay runner -- MILESTONE A.

    make replay JOB=job_1

This de-risks everything else. If the pipeline prints a correct timeline here,
the console is just presentation. If it doesn't, no amount of frontend work will
save the demo.

Do not build the console before this works.
"""

from __future__ import annotations

import argparse
import sys

from copilot import configure_logging, use_utf8_stdout
from copilot.config import get_settings, resolved_detection_config
from copilot.detect.pipeline import DetectorPipeline
from copilot.models import Anomaly, AnomalyClass
from copilot.replay.adapters.minibatch import PUBLISHED_GROUND_TRUTH, MiniBatchAdapter
from copilot.replay.engine import ReplayEngine

JOBS = ("job_1", "job_2", "job_3", "job_4")


def _t(ts: float) -> str:
    return f"[t+{ts:06.0f}s]"


def _expected(job: str) -> tuple[list[int] | None, list[int] | None]:
    truth = PUBLISHED_GROUND_TRUTH.get(job, {})
    return truth.get("expected_silent"), truth.get("expected_loud")


def print_timeline(job: str, speed: float, seed: int) -> int:
    """Run one job headlessly and print its timeline. Returns a process exit code."""
    settings = get_settings()
    adapter = MiniBatchAdapter(settings.minibatch_dir, job)

    profile = adapter.profile()
    engine = ReplayEngine(adapter.iter_samples(), speed=speed, seed=seed)
    samples = list(engine.run())

    cfg = resolved_detection_config(settings)
    baseline_s = settings.window_size_s * settings.straggler_baseline_windows

    print(f"{_t(0)} job={job} substrate=A file={adapter.path.name}")
    print(
        f"{_t(0)}   samples={profile.n_samples} workers={profile.n_workers} "
        f"timestamps={profile.n_timestamps} "
        f"t=[{profile.ts_min:.0f}..{profile.ts_max:.0f}]s "
        f"ragged={profile.is_ragged} cohort={profile.min_cohort_size}-{profile.max_cohort_size}"
    )
    print(
        f"{_t(0)}   window={cfg['window_size_s']:.0f}s stride={cfg['window_stride_s']:.0f}s "
        f"delta>{cfg['straggler_delta_pct']}pp floor>{cfg['straggler_min_divergence_pct']}% "
        f"persistence={cfg['straggler_persistence_windows']} "
        f"baseline={cfg['straggler_baseline_windows']}w ({baseline_s:.0f}s)"
    )
    print(
        f"{_t(0)}   BASELINE phase -- the first "
        f"{cfg['straggler_baseline_windows']} windows are silent by design; "
        f"each worker is learning its OWN normal"
    )

    pipeline = DetectorPipeline(settings)
    anomalies: list[Anomaly] = pipeline.run(samples)

    established = {r: b for r, b in pipeline.scorer.baselines().items() if b is not None}
    if established:
        shown = "  ".join(f"w{r}={b:+.1f}%" for r, b in sorted(established.items()))
        print(f"{_t(baseline_s)} BASELINES  {shown}")

    if not anomalies:
        print(f"{_t(profile.ts_max)} no anomalies -- clean run")

    for a in sorted(anomalies, key=lambda x: (x.detected_ts, x.suspect_rank or 0)):
        ttd = (a.detected_ts - a.onset_ts) if a.onset_ts is not None else None
        ttd_s = f"ttd={ttd:.0f}s" if ttd is not None else "ttd=n/a"
        print(
            f"{_t(a.detected_ts)} ANOMALY  {a.anomaly_class.value.upper():<6} "
            f"rank={a.suspect_rank} onset=t+{a.onset_ts:.0f}s {ttd_s} "
            f"score={a.score:.2f} sev={a.severity.value}"
        )
        print(f"{' ' * 10}   {a.summary}")

    # ---------------------------------------------------------------- verdict
    def ranks(cls: AnomalyClass) -> list[int]:
        return sorted(
            a.suspect_rank
            for a in anomalies
            if a.anomaly_class == cls and a.suspect_rank is not None
        )

    got_silent = ranks(AnomalyClass.SILENT)
    got_loud = ranks(AnomalyClass.LOUD)
    exp_silent, exp_loud = _expected(job)

    print(f"{_t(profile.ts_max)} run end")
    print()
    print(f"  SILENT stragglers : {got_silent}")
    print(f"  LOUD transients   : {got_loud}")

    if exp_silent is None and exp_loud is None:
        print(
            "  expected          : UNLABELLED -- the dataset README describes this job "
            "only qualitatively, so there is nothing to check against."
        )
        return 0

    ok = True
    if exp_silent is not None:
        match = got_silent == sorted(exp_silent)
        ok = ok and match
        print(f"  expected SILENT   : {exp_silent}  -> {'CORRECT' if match else 'MISMATCH'}")
    if exp_loud is not None:
        match = got_loud == sorted(exp_loud)
        ok = ok and match
        print(f"  expected LOUD     : {exp_loud}  -> {'CORRECT' if match else 'MISMATCH'}")

    if job == "job_2":
        print(
            "  NOTE: job_2 is the NEGATIVE CONTROL. Worker 5 sits ~+8.5% above the "
            "cohort median for the ENTIRE run and is deliberately NOT flagged -- it "
            "never changed. Silence here is the result, not the absence of one."
        )

    print()
    print(f"  VERDICT: {'CORRECT' if ok else 'INCORRECT'}")
    return 0 if ok else 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay one job headlessly (Milestone A)")
    parser.add_argument("--job", default="job_1", choices=JOBS)
    parser.add_argument(
        "--speed", type=float, default=0.0, help="0 = as fast as possible (headless default)"
    )
    parser.add_argument("--seed", type=int, default=1337)
    parser.add_argument("--print-timeline", action="store_true", default=True)
    args = parser.parse_args()

    use_utf8_stdout()
    # Timeline to stdout, logs to stderr -- preflight greps this output, and a
    # JSON log line landing between two timeline rows is noise in the grep.
    configure_logging(stream=sys.stderr)
    sys.exit(print_timeline(args.job, args.speed or get_settings().replay_speed, args.seed))


if __name__ == "__main__":
    main()
