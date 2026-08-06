"""REMOVED — no supporting data.

The Alibaba GPU Trace v2020 has NO temperature column anywhere. Not sparse:
absent. See docs/DATA_ANALYSIS.md section 5 and DECISIONS.md D-17.

Do not reimplement. Do not add a temperature metric to models.py::Metric.

Replaced by: detect/divergence.py + detect/persistence.py (Tier A), and
attribution context from machine_metric (Tier B) for causal explanation.
"""
