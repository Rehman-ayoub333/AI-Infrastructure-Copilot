"""Threshold alerting -- the baseline we are measured against.

IMPLEMENT THIS FAIRLY. This is the single most important instruction in the file.

A strawman baseline destroys the credibility of the entire benchmark, and this
audience will spot it instantly -- these are people who have configured exactly this
alerting in production. If our numbers only look good because the baseline was
crippled, the whole project is worthless.

Give the baseline every reasonable advantage:
  - sensible thresholds, not absurd ones
  - a generous detection deadline
  - credit for detecting the incident at all, even without naming the culprit

If we still win, the result means something. If we don't, that is worth knowing
before a judge finds out for us.

TODO T-36: implement.
"""

from __future__ import annotations

from copilot.models import Anomaly, Window

NAME = "baseline"


class ThresholdBaseline:
    """What teams actually run today: static thresholds on utilization and temperature."""

    name = NAME

    def evaluate(self, window: Window) -> list[Anomaly]:
        """Fire when a metric crosses a static threshold.

          - gpu_util_pct < baseline_util_threshold_pct  -> underutilization alert
          - gpu_temp_c   > baseline_temp_threshold_c    -> thermal alert
          - ecc_err_count increasing                    -> hardware alert

        Note what this structurally CANNOT catch: a rank 4% slower than its peers
        while every absolute value stays comfortably inside its threshold band. That
        gap is the product. Do not simulate the gap -- let it emerge, then measure it.
        """
        raise NotImplementedError("T-36")
