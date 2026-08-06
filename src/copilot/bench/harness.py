"""Benchmark harness -- the credibility artifact.

This is what separates the project from a demo. Anyone can show a nice UI. Almost
nobody in a hackathon will produce a measured comparison against a fair baseline on
labeled ground truth. Budget real time for it.

    make bench

TODO T-37: implement.
"""

from __future__ import annotations

import argparse

from copilot.models import BenchmarkReport, IncidentLabel


def run_benchmark(labels: list[IncidentLabel], dataset: str) -> BenchmarkReport:
    """Replay each labeled incident through both systems and score them.

    For each incident:
      1. Replay its telemetry (headless, no sleeping, max speed).
      2. Run the copilot pipeline; record first detection ts and the named culprit.
      3. Run the baseline over identical data; record the same.
      4. time_to_detect_s = first_detection_ts - label.onset_ts
         Detection after detect_deadline_ts counts as a MISS for both systems.
      5. correct_culprit: did it name the right node/device?
      6. correct_fault_class: did it name the right fault class?
         (Baseline gets no credit here -- it structurally cannot classify. Say so in
         the report rather than scoring it zero silently; the distinction is honest
         and it is also a good line in the pitch.)

    Also run the `healthy` scenario through both and count false positives. A high
    detection rate paired with a high false-positive rate is not a good result, and
    reporting only the first number is the kind of thing that gets caught in Q&A.
    """
    raise NotImplementedError("T-37")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the benchmark harness")
    parser.add_argument("--out", default="bench/results/latest.json")
    parser.add_argument("--dataset", default="synthetic")
    _ = parser.parse_args()  # CLI surface kept; implemented later
    raise NotImplementedError("T-37")


if __name__ == "__main__":
    main()
