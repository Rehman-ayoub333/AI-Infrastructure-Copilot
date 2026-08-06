"""REMOVED — no supporting data.

The trace has NO collective/NCCL latency column, no NVLink counters, no PCIe
replay counts. See docs/DATA_ANALYSIS.md section 5 and DECISIONS.md D-17.

Do not reimplement.

Replaced by: detect/divergence.py + detect/persistence.py (Tier A). The
"is it the device or the path?" question is now answered from Tier B
attribution context (machine_num_worker, machine_cpu_iowait, GPU sharing),
which is real data rather than a metric we wished we had.
"""
