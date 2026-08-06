#!/usr/bin/env python3
"""Phase 0 validation — V-01 through V-05.

Turns every [UNVERIFIED] claim in docs/VALIDATION.md into a measured number.
This is NOT application code. It is the evidence-gathering step that must pass
before any detector is written.

Usage:
    python3 scripts/validate_phase0.py --data <path-to-clusterdata> [--out results.json]

Exit code 0 = all critical assertions hold. Non-zero = a load-bearing assumption
failed and the plan needs revisiting.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

MINIBATCH_COLS = ["idx", "worker", "gpu", "time", "batch_time_norm"]

# Last-resort values, used ONLY if copilot.config cannot be imported. Kept in
# sync with config.py by hand; the import below is what normally supplies these.
FALLBACK_PARAMS = {
    "floor": 8.0,
    "delta": 5.0,
    "persistence": 3,
    "baseline_windows": 5,
    "window_s": 120.0,
    "loud_multiplier": 1.5,
}


def load_config_params() -> tuple[dict, str]:
    """Take PARAMETERS from copilot.config -- but not the algorithm.

    Why: this script kept private copies of every threshold, and when D-24 moved
    straggler_baseline_windows 10 -> 5 the script silently kept using 10 and
    failed its own gate for a reason that had nothing to do with the data.
    Parameters must have exactly one home.

    Why only the parameters: the implementation here stays deliberately
    independent of src/copilot/detect/. Two independent implementations of the
    same rule agreeing is evidence; one implementation checking itself is not.
    If the real detector develops a bug, this script is what catches it -- so it
    must not import the code it is meant to be checking.
    """
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
        from copilot.config import get_settings

        s = get_settings()
        return {
            "floor": float(s.straggler_min_divergence_pct),
            "delta": float(s.straggler_delta_pct),
            "persistence": int(s.straggler_persistence_windows),
            "baseline_windows": int(s.straggler_baseline_windows),
            "window_s": float(s.window_size_s),
            "loud_multiplier": float(s.loud_transient_multiplier),
        }, "copilot.config.Settings"
    except Exception as e:  # noqa: BLE001 -- any import/validation failure falls back
        print(
            f"WARNING: could not import copilot.config ({type(e).__name__}: {e}).\n"
            "WARNING: falling back to hardcoded defaults. These may be STALE -- the gate "
            "is no longer checking the values the application will actually use.",
            file=sys.stderr,
        )
        return dict(FALLBACK_PARAMS), f"HARDCODED FALLBACK ({type(e).__name__})"


# ----------------------------------------------------------------- helpers


def load_job(path: Path) -> pd.DataFrame:
    """job_N_norm.csv HAS a header row (unlike the main trace)."""
    df = pd.read_csv(path)
    df.columns = MINIBATCH_COLS
    return df


def pivot(df: pd.DataFrame) -> pd.DataFrame:
    """RAW samples. rows = time, cols = worker, values = batch_time_norm.

    Use ONLY for the LOUD transient detector and the threshold sweep -- both of
    those legitimately operate on individual readings.

    Do NOT use for the SILENT path. See windowize().
    """
    return df.pivot_table(index="time", columns="worker", values="batch_time_norm")


def windowize(df: pd.DataFrame, window_s: float = 120.0) -> pd.DataFrame:
    """WINDOWED. rows = window start, cols = worker, values = per-worker median.

    THIS IS THE ALGORITHM M-05/M-06 SPECIFY. The first version of this script
    treated every raw 10s sample as a window, which made "3 consecutive windows"
    mean 30 seconds instead of 360 and let 40-second blips survive as
    "sustained" degradation. That produced a false positive on job_2 worker 5
    and on job_1 worker 1 -- two acceptance cases -- for a reason that was an
    artifact of the gate, not of the detector.

    Non-overlapping (stride == size): adjacent windows sharing 75% of their
    samples would make "consecutive" a heavily correlated and much weaker
    persistence signal.
    """
    d = df.copy()
    d["win"] = (d["time"] // window_s) * window_s
    return d.pivot_table(index="win", columns="worker", values="batch_time_norm", aggfunc="median")


def divergence(wide: pd.DataFrame) -> pd.DataFrame:
    """Per-timestamp % divergence of each worker from the cohort median."""
    med = wide.median(axis=1)
    return (wide.sub(med, axis=0)).div(med, axis=0) * 100.0


def modified_z(wide: pd.DataFrame) -> pd.DataFrame:
    """Iglewicz-Hoaglin modified z-score using median and MAD.

    Median/MAD, NOT mean/stdev: with one bad worker in ten, both mean and stdev
    are dragged by the very outlier we are hunting.
    """
    med = wide.median(axis=1)
    mad = (wide.sub(med, axis=0)).abs().median(axis=1)
    mad = mad.replace(0, np.nan)  # guard: uniform cohort
    return 0.6745 * (wide.sub(med, axis=0)).div(mad, axis=0)


def longest_run(mask: pd.Series) -> int:
    """Longest run of consecutive True."""
    best = cur = 0
    for v in mask:
        cur = cur + 1 if v else 0
        best = max(best, cur)
    return best


# ----------------------------------------------------------------- V-01


def v01_full_divergence(jobs: dict[str, pd.DataFrame], window_s: float = 120.0) -> dict:
    """V-01: per-window divergence for ALL windows of every job.

    CRITICAL ASSERTION: in job_1, worker 0 sustains >=6% divergence from
    t~1000 onward. Seven sampled slices said so; this checks all of them.

    WINDOWED at 120s -- the specified algorithm, not raw samples.
    """
    out: dict = {}
    for name, df in jobs.items():
        wide = windowize(df, window_s)
        div = divergence(wide)
        late = div[div.index >= 1000]

        per_worker = {}
        for w in wide.columns:
            s = div[w]
            per_worker[int(w)] = {
                "mean_divergence_pct": round(float(s.mean()), 2),
                "median_divergence_pct": round(float(s.median()), 2),
                "p95_divergence_pct": round(float(s.quantile(0.95)), 2),
                "max_divergence_pct": round(float(s.max()), 2),
                "mean_divergence_after_t1000_pct": (
                    round(float(late[w].mean()), 2) if len(late) else None
                ),
                "windows_above_8pct": int((s > 8).sum()),
                "longest_run_above_8pct": longest_run(s > 8),
                "frac_windows_above_8pct": round(float((s > 8).mean()), 3),
            }

        out[name] = {
            "n_timestamps": int(wide.shape[0]),
            "n_workers": int(wide.shape[1]),
            "t_min": float(wide.index.min()),
            "t_max": float(wide.index.max()),
            "sample_interval_s": round(float(np.median(np.diff(wide.index))), 1),
            "value_min": float(wide.min().min()),
            "value_max": float(wide.max().max()),
            "cohort_median_start": round(float(wide.median(axis=1).iloc[0]), 1),
            "cohort_median_end": round(float(wide.median(axis=1).iloc[-1]), 1),
            "per_worker": per_worker,
        }
    return out


# ----------------------------------------------------------------- V-02


def detect_silent(
    div: pd.DataFrame, baseline_windows: int, delta_pct: float, persistence: int, floor_pct: float
) -> dict[int, dict]:
    """CORRECTED rule (D-22): delta from each worker's OWN baseline.

    The previous rule -- absolute divergence > floor, sustained -- flagged
    job_2 worker 5 on the negative control. Worker 5 is stably slow, not
    degrading. Level does not separate; change does.
    """
    hits: dict[int, dict] = {}
    for w in div.columns:
        s = div[w].dropna()
        if len(s) <= baseline_windows:
            continue
        baseline = float(s.iloc[:baseline_windows].median())
        rest = s.iloc[baseline_windows:]
        over = (rest - baseline > delta_pct) & (rest > floor_pct)
        run = longest_run(over)
        if run >= persistence:
            first = next((t for t, v in over.items() if v), None)
            hits[int(w)] = {
                "baseline_divergence_pct": round(baseline, 2),
                "mean_after_baseline_pct": round(float(rest.mean()), 2),
                "delta_pp": round(float(rest.mean()) - baseline, 2),
                "longest_run": int(run),
                "onset_ts": float(first) if first is not None else None,
            }
    return hits


def v02_control_false_positives(
    jobs: dict[str, pd.DataFrame],
    floor_pct: float,
    persistence: int,
    delta_pct: float,
    baseline_windows: int,
    window_s: float = 120.0,
) -> dict:
    """V-02: does the CORRECTED rule stay silent on job_2?

    CRITICAL ASSERTION: zero silent-straggler detections on job_2.

    Also runs the OLD (absolute-level) rule so the report shows the failure the
    correction fixes -- that contrast is a good slide.
    """
    out: dict = {
        "control_job": "job_2",
        "corrected_rule": {
            "delta_pct": delta_pct,
            "baseline_windows": baseline_windows,
            "persistence": persistence,
            "floor_pct": floor_pct,
            "window_s": window_s,
        },
    }

    corrected, old, per_sample = {}, {}, {}
    for name, df in jobs.items():
        # WINDOWED -- the specified algorithm.
        div = divergence(windowize(df, window_s))
        corrected[name] = detect_silent(div, baseline_windows, delta_pct, persistence, floor_pct)
        old[name] = {
            int(w): round(float(div[w].mean()), 2)
            for w in div.columns
            if longest_run(div[w] > floor_pct) >= persistence
        }
        # Diagnostic only: the per-sample view, kept so the report can show WHY
        # windowing matters. A 40s blip survives here and is absorbed above.
        div_raw = divergence(pivot(df))
        per_sample[name] = detect_silent(
            div_raw, baseline_windows, delta_pct, persistence, floor_pct
        )

    out["corrected_detections"] = corrected
    out["old_absolute_rule_detections"] = old
    out["per_sample_detections_DIAGNOSTIC"] = per_sample
    out["control_detections_corrected"] = len(corrected.get("job_2", {}))
    out["control_detections_old_rule"] = len(old.get("job_2", {}))
    out["control_detections_per_sample"] = len(per_sample.get("job_2", {}))

    # Windowing sensitivity -- shows the failure was an artifact of the gate.
    win_grid = {}
    for w in [30, 60, 90, 120, 180]:
        for bw in [3, 5, 8, 10]:
            win_grid[f"window{w}_baseline{bw}"] = {
                name: sorted(
                    detect_silent(
                        divergence(windowize(df, w)), bw, delta_pct, persistence, floor_pct
                    ).keys()
                )
                for name, df in jobs.items()
            }
    out["windowing_grid"] = win_grid

    # Threshold sensitivity at the chosen windowing.
    grid = {}
    for d in [3, 4, 5, 6, 8, 10]:
        for p in [2, 3, 5]:
            grid[f"delta{d}_persist{p}"] = {
                name: len(
                    detect_silent(
                        divergence(windowize(df, window_s)), baseline_windows, d, p, floor_pct
                    )
                )
                for name, df in jobs.items()
            }
    out["sensitivity_grid"] = grid
    return out


def detect_loud(wide_raw: pd.DataFrame, multiplier: float) -> dict[int, dict]:
    """LOUD transient: any single sample above `multiplier` x cohort median.

    RAW SAMPLES, NOT WINDOWS -- and this is the opposite choice from the SILENT
    path on purpose. A 120s window median is a low-pass filter; it is exactly
    what makes "sustained" mean sustained for the silent straggler, and it is
    exactly what would erase a short spike. job_1 worker 6 fires on 6 samples
    (~70s). Windowed, that is a fraction of one window's median and vanishes.

    Baseline-independent by design: a spike is loud regardless of where the
    worker normally sits. No baseline phase, no persistence requirement.
    """
    med = wide_raw.median(axis=1)
    over = wide_raw.gt(med * multiplier, axis=0)
    div = (wide_raw.sub(med, axis=0)).div(med, axis=0) * 100.0

    hits: dict[int, dict] = {}
    for w in wide_raw.columns:
        firing = wide_raw.index[over[w]]
        if len(firing) == 0:
            continue
        hits[int(w)] = {
            "n_samples": int(len(firing)),
            "first_ts": float(firing.min()),
            "last_ts": float(firing.max()),
            "peak_value": float(wide_raw.loc[firing, w].max()),
            "peak_divergence_pct": round(float(div.loc[firing, w].max()), 2),
            "cohort_median_at_peak": round(float(med.loc[firing].median()), 1),
        }
    return hits


def v02c_loud_transients(jobs: dict[str, pd.DataFrame], multiplier: float) -> dict:
    """Acceptance case 2, and the negative control for the LOUD path.

    CRITICAL ASSERTION: job_1 worker 6 detected, onset in t=1800-1950.
    CRITICAL ASSERTION: job_2 produces zero LOUD detections.

    This path was previously untested. The gate asserted on the SILENT rule
    only, so acceptance case 2 was protected by nothing and a regression in the
    loud path would have shipped silently.
    """
    per_job = {name: detect_loud(pivot(df), multiplier) for name, df in jobs.items()}
    return {
        "multiplier": multiplier,
        "detections": per_job,
        "control_detections_job_2": len(per_job.get("job_2", {})),
    }


def v05b_data_quality(jobs: dict[str, pd.DataFrame]) -> dict:
    """Raggedness and degenerate series (D-23).

    MEASURED: job_2 has 2403 data rows -- not divisible by 10 -- and its tail
    contains only worker 0 at a constant 710.
    """
    out = {}
    for name, df in jobs.items():
        wide = pivot(df)
        per_ts_count = wide.notna().sum(axis=1)
        const_workers = [
            int(w) for w in wide.columns if float(wide[w].dropna().tail(20).std() or 0) == 0.0
        ]
        out[name] = {
            "n_rows": int(len(df)),
            "rows_divisible_by_10": bool(len(df) % 10 == 0),
            "is_ragged": bool(per_ts_count.nunique() > 1),
            "min_cohort_size": int(per_ts_count.min()),
            "max_cohort_size": int(per_ts_count.max()),
            "timestamps_below_min_cohort_4": int((per_ts_count < 4).sum()),
            "workers_with_constant_tail": const_workers,
        }
    return out


# ----------------------------------------------------------------- V-03


def v03_threshold_sweep(job1: pd.DataFrame, silent_worker: int = 0) -> dict:
    """V-03: sweep a static absolute threshold 400-900 on job_1.

    Report the baseline's BEST achievable operating point. Proving it fails at
    its own optimum is far stronger than beating a badly tuned baseline -- and
    this audience has configured exactly this alerting in production.
    """
    wide = pivot(job1)
    rows = []
    for thr in range(400, 901, 20):
        over = wide > thr
        per_worker_hits = over.sum(axis=0)
        silent_hits = int(per_worker_hits.get(silent_worker, 0))
        other_hits = int(per_worker_hits.drop(index=silent_worker).sum())
        workers_firing = int((per_worker_hits > 0).sum())
        rows.append(
            {
                "threshold": thr,
                "silent_worker_hits": silent_hits,
                "other_worker_hits": other_hits,
                "n_workers_firing": workers_firing,
                # "isolates" = fires on the silent worker AND nobody else
                "isolates_silent_worker": bool(silent_hits > 0 and other_hits == 0),
            }
        )
    isolating = [r for r in rows if r["isolates_silent_worker"]]
    return {
        "sweep": rows,
        "any_threshold_isolates_silent_worker": len(isolating) > 0,
        "isolating_thresholds": [r["threshold"] for r in isolating],
        "silent_worker": silent_worker,
    }


# ----------------------------------------------------------------- V-04


def v04_cov_corpus(path: Path, z_thresh: float = 2.0, persistence: int = 3) -> dict:
    """V-04: melt coefficient_variation.csv and count candidate episodes.

    Wide format: row = job, cols 0..1999 = time index, right-padded with empties.
    """
    cov = pd.read_csv(path, index_col=0)
    episodes = 0
    jobs_with_episode = 0
    lengths = []
    for job in cov.index:
        s = cov.loc[job].dropna().astype(float)
        if len(s) < 20:
            continue
        lengths.append(len(s))
        med, mad = s.median(), (s - s.median()).abs().median()
        if mad == 0:
            continue
        z = 0.6745 * (s - med) / mad
        run = longest_run(z > z_thresh)
        if run >= persistence:
            jobs_with_episode += 1
            episodes += int((z > z_thresh).sum())
    return {
        "n_jobs": int(cov.shape[0]),
        "max_columns": int(cov.shape[1]),
        "median_job_length": int(np.median(lengths)) if lengths else 0,
        "jobs_with_sustained_episode": jobs_with_episode,
        "total_elevated_windows": episodes,
        "z_threshold": z_thresh,
        "persistence": persistence,
    }


# ----------------------------------------------------------------- V-05


def v05_tier_b(data_dir: Path) -> dict:
    """V-05: Tier B counts via DuckDB streaming (never load these whole).

    Main-trace CSVs have NO header row -- names come from the .header files.
    """
    try:
        import duckdb
    except ImportError:
        return {"skipped": "duckdb not installed"}

    con = duckdb.connect()
    out: dict = {}

    def cols(name: str) -> list[str]:
        return (data_dir / f"{name}.header").read_text().strip().split(",")

    try:
        tcols = cols("pai_task_table")
        task = data_dir / "pai_task_table.csv"
        out["task_status_counts"] = con.execute(
            f"SELECT status, count(*) FROM read_csv_auto('{task}', header=false, "
            f"names={tcols}) GROUP BY status ORDER BY 2 DESC"
        ).fetchall()
        out["tasks_with_cohort_ge4"] = con.execute(
            f"SELECT count(*) FROM read_csv_auto('{task}', header=false, names={tcols}) "
            f"WHERE inst_num >= 4 AND task_name = 'worker'"
        ).fetchone()[0]
        out["gpu_type_mix"] = con.execute(
            f"SELECT gpu_type, count(*) FROM read_csv_auto('{task}', header=false, "
            f"names={tcols}) GROUP BY gpu_type ORDER BY 2 DESC"
        ).fetchall()
    except Exception as e:  # noqa: BLE001
        out["task_error"] = str(e)[:300]

    try:
        scols = cols("pai_machine_spec")
        spec = data_dir / "pai_machine_spec.csv"
        out["machines_total"] = con.execute(
            f"SELECT count(*) FROM read_csv_auto('{spec}', header=false, names={scols})"
        ).fetchone()[0]
        out["machines_with_gpu"] = con.execute(
            f"SELECT count(*) FROM read_csv_auto('{spec}', header=false, names={scols}) "
            f"WHERE cap_gpu > 0"
        ).fetchone()[0]
    except Exception as e:  # noqa: BLE001
        out["spec_error"] = str(e)[:300]

    return out


# ----------------------------------------------------------------- main


def main() -> int:
    # Parameters come from copilot.config; the algorithm below does not.
    cfg, cfg_source = load_config_params()

    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, help="path to clusterdata/")
    ap.add_argument("--out", default="phase0_results.json")
    ap.add_argument(
        "--floor",
        type=float,
        default=cfg["floor"],
        help=f"sanity-gate floor %% (default from {cfg_source})",
    )
    ap.add_argument(
        "--persistence",
        type=int,
        default=cfg["persistence"],
        help=f"consecutive windows required, D-20 (default from {cfg_source})",
    )
    ap.add_argument(
        "--delta",
        type=float,
        default=cfg["delta"],
        help=f"pp above own baseline, D-22 (default from {cfg_source})",
    )
    ap.add_argument(
        "--baseline-windows",
        type=int,
        default=cfg["baseline_windows"],
        help=f"windows establishing each worker's own baseline, D-24 (from {cfg_source})",
    )
    ap.add_argument(
        "--window-s",
        type=float,
        default=cfg["window_s"],
        help=f"detector window in seconds, D-24 (default from {cfg_source})",
    )
    ap.add_argument(
        "--loud-multiplier",
        type=float,
        default=cfg["loud_multiplier"],
        help=f"x cohort median for a LOUD transient (default from {cfg_source})",
    )
    args = ap.parse_args()

    root = Path(args.data) / "cluster-trace-gpu-v2020"
    mb = root / "mini-batch-time" / "data"
    main_data = root / "data"

    jobs = {f"job_{i}": load_job(mb / f"job_{i}_norm.csv") for i in (1, 2, 3, 4)}

    # Record where every parameter came from -- a result is not reproducible if
    # you cannot tell which config produced it.
    resolved = {
        "source": cfg_source,
        "floor_pct": args.floor,
        "delta_pct": args.delta,
        "persistence_windows": args.persistence,
        "baseline_windows": args.baseline_windows,
        "window_s": args.window_s,
        "loud_multiplier": args.loud_multiplier,
    }
    print(f"Resolved parameters (source: {cfg_source}):")
    for k, v in resolved.items():
        if k != "source":
            print(f"  {k:22s} = {v}")
    print()

    results = {
        "resolved_config": resolved,
        "V01_full_divergence": v01_full_divergence(jobs, args.window_s),
        "V02_control_false_positives": v02_control_false_positives(
            jobs,
            args.floor,
            args.persistence,
            args.delta,
            args.baseline_windows,
            args.window_s,
        ),
        "V02c_loud_transients": v02c_loud_transients(jobs, args.loud_multiplier),
        "V03_threshold_sweep": v03_threshold_sweep(jobs["job_1"]),
        "V04_cov_corpus": v04_cov_corpus(mb / "coefficient_variation.csv"),
        "V05_tier_b": v05_tier_b(main_data),
        "V05b_data_quality": v05b_data_quality(jobs),
    }

    Path(args.out).write_text(json.dumps(results, indent=2, default=str))

    # ------------------------------------------------- critical assertions
    failures = []

    j1 = results["V01_full_divergence"]["job_1"]["per_worker"]
    w0_late = j1[0]["mean_divergence_after_t1000_pct"]
    if w0_late is None or w0_late < 6.0:
        failures.append(f"V-01 worker 0 late divergence {w0_late}% < 6% -- claim not supported")

    ctrl = results["V02_control_false_positives"]["control_detections_corrected"]
    if ctrl != 0:
        failures.append(
            f"V-02 control job_2 produced {ctrl} detections under the CORRECTED rule "
            "-- the delta/baseline fix is insufficient, stop and reassess"
        )

    j1_hits = results["V02_control_false_positives"]["corrected_detections"].get("job_1", {})
    if 0 not in j1_hits:
        failures.append("V-02b corrected rule FAILED to detect job_1 worker 0 -- fix overshot")

    if results["V03_threshold_sweep"]["any_threshold_isolates_silent_worker"]:
        thr = results["V03_threshold_sweep"]["isolating_thresholds"]
        failures.append(f"V-03 a static threshold DOES isolate worker 0 at {thr} -- pitch invalid")

    # Acceptance case 2 -- the LOUD path. Previously unasserted.
    loud_j1 = results["V02c_loud_transients"]["detections"].get("job_1", {})
    if 6 not in loud_j1:
        failures.append(
            "V-02c LOUD detector did NOT fire on job_1 worker 6 -- acceptance case 2 broken"
        )
    else:
        onset = loud_j1[6]["first_ts"]
        if not (1800.0 <= onset <= 1950.0):
            failures.append(
                f"V-02c job_1 worker 6 LOUD onset t={onset} is outside the required "
                "1800-1950 window -- acceptance case 2 broken"
            )

    loud_ctrl = results["V02c_loud_transients"]["control_detections_job_2"]
    if loud_ctrl != 0:
        failures.append(
            f"V-02c control job_2 produced {loud_ctrl} LOUD detections -- must be zero"
        )

    # ASCII only. Non-ASCII markers crash under Windows cp1252 and the
    # traceback hides which assertion actually failed -- exactly when you most
    # need to read it.
    print(json.dumps(results, indent=2, default=str)[:6000])
    print("\n" + "=" * 70)
    if failures:
        print("CRITICAL ASSERTION FAILURES:")
        for f in failures:
            print("  [FAIL]", f)
        return 1
    print("[PASS] All critical assertions hold. Phase 0 passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
