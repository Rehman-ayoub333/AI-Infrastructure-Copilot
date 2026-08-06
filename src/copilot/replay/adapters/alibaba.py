"""SPLIT — see minibatch.py and pai.py.

This module assumed one Alibaba dataset with time-series telemetry. Analysis
showed there are two distinct substrates with different shapes and no join key
between them (DATA_ANALYSIS.md, DECISIONS.md D-16):

  adapters/minibatch.py  Substrate A -- per-worker per-10s time series,
                         4 jobs, published straggler ground truth.
                         Detection lives here.

  adapters/pai.py        Substrate B -- per-instance LIFETIME AGGREGATES,
                         ~6,500 GPUs, machine attribution.
                         Attribution and cost live here.

It also targeted "~120 annotated failure cases", which belong to a DIFFERENT
Alibaba trace (the microservices V2 release). This GPU trace has no annotated
failures -- only a status column.
"""
