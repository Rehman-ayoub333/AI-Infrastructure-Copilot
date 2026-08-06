"""`make demo` -- the exact sequence shown to judges.

Requirements, all non-negotiable:
  - runs OFFLINE (no network; the agent falls back if the API is unreachable)
  - DETERMINISTIC under the fixed seed -- identical every run
  - under 5 minutes
  - never raises to the terminal; any failure degrades to the fallback path

Rehearse the failure path: unset ANTHROPIC_API_KEY, run this, confirm nothing
visibly breaks. Do that before you trust the demo.

See docs/DEMO_SCRIPT.md for the narration.

TODO T-43: implement.
"""

from __future__ import annotations

import argparse

from copilot import configure_logging


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the judge-facing demo")
    parser.add_argument("--seed", type=int, default=1337)
    parser.add_argument("--offline", action="store_true", help="Force fallback diagnosis")
    _ = parser.parse_args()  # CLI surface kept; implemented later

    configure_logging()
    raise NotImplementedError("T-43")


if __name__ == "__main__":
    main()
