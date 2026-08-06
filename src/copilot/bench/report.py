"""Render benchmark results.

The output of this is a slide. Format it so it can be screenshotted directly into the
deck without reformatting.

TODO T-38: implement.
"""

from __future__ import annotations

import argparse

from copilot.models import BenchmarkReport


def summarize(report: BenchmarkReport, system: str) -> dict[str, float]:
    """detection_rate, median_time_to_detect_s, culprit_accuracy, false_positives_per_day."""
    raise NotImplementedError("T-38")


def render_table(report: BenchmarkReport) -> str:
    """Two columns: baseline vs. copilot. Rich table.

    Show unflattering numbers too. Judges have seen a hundred decks where every
    number favours the presenter; the one that shows a weakness and explains it
    reads as trustworthy.
    """
    raise NotImplementedError("T-38")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("results", help="Path to results JSON")
    _ = parser.parse_args()  # CLI surface kept; implemented later
    raise NotImplementedError("T-38")


if __name__ == "__main__":
    main()
