"""Deterministic rule-based diagnosis.

Used when COPILOT_AGENT_ENABLED=false or the API is unreachable. Worse than the
agent; always available. This is what guarantees `make demo` runs on a laptop in
airplane mode -- which is the difference between a demo that might fail on stage and
one that cannot.

Rehearse the failure path: pull the API key, run the demo, confirm nothing visibly
breaks.

TODO T-21: implement.
"""

from __future__ import annotations

from copilot.models import Anomaly, Diagnosis


def diagnose(anomaly: Anomaly) -> Diagnosis:
    """Rule-based mapping from anomaly signature to fault class.

    Rules (keep them simple and honest):
      - straggler + elevated normalized temp on same device -> THERMAL_THROTTLE
      - straggler + depressed net_tx/rx on same node        -> NIC_DEGRADATION
      - straggler alone, no supporting signal               -> SILENT_STRAGGLER
      - rising ecc_err_count                                -> ECC_STORM
      - collective latency outlier, device metrics normal   -> NVLINK_FAULT
      - anything else                                       -> UNKNOWN

    Set used_fallback=True and cap confidence at ~0.6. The fallback should not
    pretend to the same certainty as the agent -- and a visible confidence drop is
    an honest signal, not a weakness.
    """
    raise NotImplementedError("T-21")
