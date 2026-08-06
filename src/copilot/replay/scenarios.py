"""REMOVED — synthetic scenarios are out of scope.

Real data now carries the demo. We replay four actual jobs from
mini-batch-time/ with published ground truth; a synthetic generator would be
weaker evidence AND more work.

Demoted to Icebox in FEATURES.md ("Removed in the data-analysis pass").

Replaced by: replay/adapters/minibatch.py

If the labelled corpus proves too small (RISK_ANALYSIS.md R-07), the preferred
expansion is injecting known degradation into job_2 -- which gives a REAL noise
floor -- not generating fully synthetic telemetry.
"""
