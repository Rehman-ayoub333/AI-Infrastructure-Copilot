"""Diagnosis -> executable runbook.

This is what separates the project from a monitoring dashboard. Grafana tells you
something is wrong. This tells you what to type. Lead with it in the demo.

Steps must be CONCRETE: real device IDs, real step numbers, copy-pasteable commands.
A runbook that says "investigate the affected node" is worthless and a judge will
notice immediately.

TODO T-23: implement.
"""

from __future__ import annotations

from copilot.models import CostImpact, Diagnosis, Runbook


def build_runbook(diagnosis: Diagnosis, impact: CostImpact, job_context: dict) -> Runbook:
    """Generate ordered remediation steps.

    Per fault class, roughly:

      THERMAL_THROTTLE
        1. Cordon the node so the scheduler stops placing work there (LOW, automatable)
        2. Checkpoint at the current step (LOW, automatable)
        3. Restart the job excluding the node (MEDIUM, not automatable)
        4. File a hardware ticket: check airflow, thermal paste, fan curve (LOW)

      NIC_DEGRADATION
        1. Confirm with a link-level counter check (LOW, automatable)
        2. Cordon (LOW, automatable)
        3. Drain and reschedule off the affected rack (MEDIUM)
        4. Escalate to network ops with the specific link (LOW)

      ECC_STORM
        1. Checkpoint IMMEDIATELY -- correctable errors precede uncorrectable ones
           (LOW, automatable)
        2. Cordon (LOW, automatable)
        3. Restart excluding the device (MEDIUM)
        4. RMA the device (HIGH, never automatable)

    Rules:
      - Only LOW risk steps may set automatable=True. No exceptions.
      - Every command must reference the ACTUAL culprit ID from the diagnosis.
      - estimated_savings_usd = impact.projected_waste_usd (what we avoid by acting)
      - If diagnosis.confidence < 0.5, the first step should be a verification step,
        not an action. Acting on a coin-flip diagnosis is how tools lose operators'
        trust permanently.
    """
    raise NotImplementedError("T-23")
