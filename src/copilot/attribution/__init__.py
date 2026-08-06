"""Substrate B attribution — M-08.

Turns "worker X is slow" into "here is the machine, and here is what else was
running on it". This is what makes root-cause analysis FOUNDED rather than
illustrative.

CRITICAL CONSTRAINT: Substrate A (mini-batch) and Substrate B (PAI trace) share
NO join key. Everything this package returns is context from the SAME CLUSTER,
not from the specific Substrate A worker. Every result carries `provenance` and
the agent is forbidden from asserting causation across the boundary.
See DECISIONS.md D-16 and DATA_FLOW.md section 3.
"""
