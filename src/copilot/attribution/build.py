"""One-time Substrate B build: CSV -> Parquet -> materialised attribution table.

    make attribution

Takes a few minutes and is done ONCE per clone. Everything downstream calls
`attribution_ready()` and degrades to detection-only when this has not been run,
so a machine that has never built it can still run the demo.
"""

from __future__ import annotations

import argparse
import sys

from copilot.attribution.context import attribution_ready, build_attribution
from copilot.config import get_settings
from copilot.replay.adapters.pai import convert_all, parquet_ready


def main() -> int:
    parser = argparse.ArgumentParser(description="Build Substrate B attribution (one time)")
    parser.add_argument("--force", action="store_true", help="rebuild even if present")
    args = parser.parse_args()

    settings = get_settings()

    if attribution_ready(settings) and not args.force:
        print("Substrate B attribution already built -- nothing to do.")
        print(f"  db: {settings.db_path}")
        return 0

    if not settings.pai_dir.exists():
        print(f"Substrate B source CSVs not found at {settings.pai_dir}.", file=sys.stderr)
        print(
            "Attribution is OPTIONAL: detection, the benchmark and the demo all run "
            "without it. Set COPILOT_CLUSTERDATA_DIR if the trace is elsewhere.",
            file=sys.stderr,
        )
        return 0  # not an error -- the rest of the system does not need it

    if not parquet_ready(settings) or args.force:
        print("Converting Substrate B CSV -> Parquet (~1 min)...")
        total = 0
        for r in convert_all(settings, overwrite=args.force):
            total += r.bytes_out
            print(f"  {r.table:24s} {r.bytes_out / 1e6:7.1f} MB")
        print(f"  {'TOTAL':24s} {total / 1e6:7.1f} MB")

    print("Materialising the attribution table (~95s, once)...")
    integrity = build_attribution(settings)
    for key, value in integrity.items():
        print(f"  {key:20s} {value:,}")

    if integrity["orphans"] or integrity["fanout"]:
        print(
            f"FAIL: orphans={integrity['orphans']} fanout={integrity['fanout']} "
            "-- both must be zero (M-08).",
            file=sys.stderr,
        )
        return 1

    print(f"Done. Persisted to {settings.db_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
