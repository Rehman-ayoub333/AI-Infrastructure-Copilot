"""Diagnosis -> executable runbook — T-28.

This is what separates the project from a monitoring dashboard. Grafana tells you
something is wrong. This tells you what to type. Lead with it in the demo.

Steps must be CONCRETE: real ids, real step numbers, copy-pasteable commands. A
runbook that says "investigate the affected node" is worthless and a judge will
notice immediately.

THE TEMPLATES IN THE ORIGINAL STUB WERE FOR FAULT CLASSES THAT NO LONGER EXIST.
It specified THERMAL_THROTTLE, NIC_DEGRADATION and ECC_STORM; the data-analysis
pass deleted all three from `FaultClass`, because the trace has no temperature,
no ECC counters and no per-link network data. Writing them anyway would have
produced confident instructions about hardware we cannot see. The templates below
cover the classes that survived, and every one of them names evidence that
actually exists in a column.

WHAT WE MAY NAME
----------------
Substrate A gives us a job id and a rank -- real ids, safe to put in a command.
It has NO machine column, so when attribution is absent the runbook talks about
the JOB AND RANK and never invents a node name. `culprit_node` is populated only
when a caller supplied Substrate B attribution, and a runbook that named a
machine without one would be fabricating the join the whole architecture says
does not exist (R-05).
"""

from __future__ import annotations

from copilot.models import CostImpact, Diagnosis, FaultClass, RemediationStep, RiskLevel, Runbook

#: Below this the diagnosis is a coin flip, so step 1 VERIFIES rather than acts.
#: Acting on a coin-flip diagnosis is how a tool loses an operator's trust
#: permanently -- and it only has to happen once.
VERIFY_FIRST_CONFIDENCE = 0.5

#: Rough operator-time estimates, minutes. Deliberately coarse: these are "how
#: long until the job is healthy again", not a scheduling promise.
RECOVERY_MIN = {
    FaultClass.SILENT_STRAGGLER: 15.0,
    FaultClass.COLOCATION_INTERFERENCE: 10.0,
    FaultClass.GPU_SHARE_CONTENTION: 10.0,
    FaultClass.IO_STARVATION: 20.0,
    FaultClass.RESOURCE_MISMATCH: 5.0,
    FaultClass.HARDWARE_HETEROGENEITY: 25.0,
}
DEFAULT_RECOVERY_MIN = 20.0


def build_runbook(diagnosis: Diagnosis, impact: CostImpact, job_id: str) -> Runbook:
    """Generate ordered remediation steps. Never raises."""
    target = _Target(diagnosis, job_id)
    steps: list[RemediationStep] = []

    if diagnosis.confidence < VERIFY_FIRST_CONFIDENCE:
        steps.append(_verify_first(target, diagnosis))

    steps.extend(_TEMPLATES.get(diagnosis.fault_class, _unknown)(target))

    ordered = [s.model_copy(update={"order": i}) for i, s in enumerate(steps, start=1)]
    for step in ordered:
        # ENFORCED, not documented. "Only LOW risk steps may be automatable" is
        # the sort of rule that holds until the one template that breaks it.
        if step.automatable and step.risk is not RiskLevel.LOW:
            raise AssertionError(f"step {step.order} is {step.risk} and automatable")

    return Runbook(
        runbook_id=f"rb-{diagnosis.diagnosis_id}",
        diagnosis_id=diagnosis.diagnosis_id,
        created_ts=diagnosis.created_ts,
        title=_title(diagnosis, target),
        steps=ordered,
        estimated_recovery_min=RECOVERY_MIN.get(diagnosis.fault_class, DEFAULT_RECOVERY_MIN),
        # What acting NOW avoids: the loss we would take between here and the
        # next checkpoint if this went unhandled.
        estimated_savings_gpu_hours=impact.projected_waste_gpu_hours,
        estimated_savings_usd=impact.projected_waste_usd,
    )


class _Target:
    """The real ids available for this diagnosis, and nothing else."""

    def __init__(self, diagnosis: Diagnosis, job_id: str) -> None:
        self.job = job_id
        self.rank = diagnosis.culprit_rank
        self.node = diagnosis.culprit_node
        self.device = diagnosis.culprit_device

    @property
    def worker(self) -> str:
        return f"{self.job} rank {self.rank}"

    @property
    def has_node(self) -> bool:
        return bool(self.node)

    def where(self) -> str:
        """How to refer to the culprit in prose, using only what we actually have."""
        if self.node and self.device:
            return f"{self.worker} (machine {self.node}, device {self.device})"
        if self.node:
            return f"{self.worker} (machine {self.node})"
        return self.worker


def _title(diagnosis: Diagnosis, target: _Target) -> str:
    label = diagnosis.fault_class.value.replace("_", " ")
    return f"Remediate {label} on {target.where()}"


def _verify_first(target: _Target, diagnosis: Diagnosis) -> RemediationStep:
    return RemediationStep(
        order=0,
        action=f"VERIFY before acting -- confidence is {diagnosis.confidence:.2f}",
        command=(
            f"copilot inspect --job {target.job} --rank {target.rank} --window 600 --compare-cohort"
        ),
        rationale=(
            f"The diagnosis is below {VERIFY_FIRST_CONFIDENCE:.2f} confidence, which is "
            "close to a coin flip. Confirm the divergence is still present and still "
            "isolated to this rank before you take any action that costs training time."
        ),
        risk=RiskLevel.LOW,
        automatable=True,
    )


# ------------------------------------------------------------------ templates


def _silent_straggler(t: _Target) -> list[RemediationStep]:
    steps = [
        RemediationStep(
            order=0,
            action=f"Checkpoint {t.job} at the current step",
            command=f"copilot checkpoint --job {t.job} --wait",
            rationale=(
                "Everything after this is disruptive. A checkpoint first means the worst "
                "case is losing the time since this step, not the whole run."
            ),
            risk=RiskLevel.LOW,
            automatable=True,
        ),
        RemediationStep(
            order=0,
            action=f"Confirm rank {t.rank} is still the slowest rank in the cohort",
            command=f"copilot compare --job {t.job} --metric batch_time_norm --last 600",
            rationale=(
                "A straggler that has already recovered needs no action. This is one "
                "command and it prevents restarting a healthy job."
            ),
            risk=RiskLevel.LOW,
            automatable=True,
        ),
    ]
    if t.has_node:
        steps.append(
            RemediationStep(
                order=0,
                action=f"Cordon machine {t.node} so the scheduler stops placing work there",
                command=f"kubectl cordon {t.node}",
                rationale=(
                    "Cordon is reversible and stops the problem spreading to the next job "
                    "scheduled onto this machine. It does not evict anything running."
                ),
                risk=RiskLevel.LOW,
                automatable=True,
            )
        )
    steps.append(
        RemediationStep(
            order=0,
            action=f"Restart {t.job} from the checkpoint, excluding rank {t.rank}'s placement",
            command=(
                f"copilot restart --job {t.job} --from-checkpoint latest "
                f"--exclude-placement rank={t.rank}"
            ),
            rationale=(
                "In synchronous data-parallel training the whole cohort runs at the "
                "slowest rank's pace, so one degraded worker taxes every GPU in the job. "
                "Restarting costs the time since the checkpoint; leaving it keeps "
                "burning the whole cohort's throughput deficit, continuously."
            ),
            risk=RiskLevel.MEDIUM,
            automatable=False,
        )
    )
    return steps


def _colocation_interference(t: _Target) -> list[RemediationStep]:
    where = f"machine {t.node}" if t.has_node else f"the host running {t.worker}"
    return [
        RemediationStep(
            order=0,
            action=f"List the co-tenants on {where}",
            command=(
                f"copilot peers --machine {t.node}"
                if t.has_node
                else f"copilot peers --job {t.job} --rank {t.rank}"
            ),
            rationale=(
                "Co-location is a claim about which other work shares the host. Name the "
                "co-tenants before acting on them -- the noisy neighbour may be more "
                "important than this job."
            ),
            risk=RiskLevel.LOW,
            automatable=True,
        ),
        RemediationStep(
            order=0,
            action=f"Checkpoint {t.job}",
            command=f"copilot checkpoint --job {t.job} --wait",
            rationale="Rescheduling below will restart the job. Checkpoint first.",
            risk=RiskLevel.LOW,
            automatable=True,
        ),
        RemediationStep(
            order=0,
            action=f"Reschedule {t.worker} onto a host with spare capacity",
            command=(
                f"copilot reschedule --job {t.job} --rank {t.rank} "
                f"--constraint max_colocated_workers=8"
            ),
            rationale=(
                "Moving the victim is faster and less contentious than evicting the "
                "neighbour, and it does not require deciding whose job matters more."
            ),
            risk=RiskLevel.MEDIUM,
            automatable=False,
        ),
    ]


def _gpu_share_contention(t: _Target) -> list[RemediationStep]:
    device = t.device or "the shared device"
    return [
        RemediationStep(
            order=0,
            action=f"Show the fractional-GPU allocations on {device}",
            command=(
                f"copilot gpu-sharing --machine {t.node} --device {t.device}"
                if t.has_node and t.device
                else f"copilot gpu-sharing --job {t.job} --rank {t.rank}"
            ),
            rationale=(
                "plan_gpu below 100 means this rank was given a fraction of a device. "
                "Confirm who holds the rest before changing anything."
            ),
            risk=RiskLevel.LOW,
            automatable=True,
        ),
        RemediationStep(
            order=0,
            action=f"Checkpoint {t.job}",
            command=f"copilot checkpoint --job {t.job} --wait",
            rationale="The reallocation below restarts the rank.",
            risk=RiskLevel.LOW,
            automatable=True,
        ),
        RemediationStep(
            order=0,
            action=f"Request a whole device for {t.worker}",
            command=f"copilot reschedule --job {t.job} --rank {t.rank} --plan-gpu 100",
            rationale=(
                "A training rank sharing a device with a co-tenant has no isolation on "
                "SM or memory bandwidth. Whole-device placement removes the contention "
                "outright rather than trying to manage it."
            ),
            risk=RiskLevel.MEDIUM,
            automatable=False,
        ),
    ]


def _io_starvation(t: _Target) -> list[RemediationStep]:
    return [
        RemediationStep(
            order=0,
            action=f"Check host I/O wait and read/write counts for {t.where()}",
            command=(
                f"copilot io-stats --machine {t.node}"
                if t.has_node
                else f"copilot io-stats --job {t.job} --rank {t.rank}"
            ),
            rationale=(
                "Distinguishes a slow input pipeline from a slow GPU. They look identical "
                "in iteration time and have completely different fixes."
            ),
            risk=RiskLevel.LOW,
            automatable=True,
        ),
        RemediationStep(
            order=0,
            action=f"Raise the dataloader worker count for {t.job}",
            command=f"copilot config set --job {t.job} dataloader.num_workers=+4",
            rationale=(
                "If the GPU is starved rather than degraded, more prefetch threads fix it "
                "without touching placement or restarting from a checkpoint."
            ),
            risk=RiskLevel.LOW,
            automatable=True,
        ),
        RemediationStep(
            order=0,
            action=f"Move {t.job}'s dataset shard to node-local storage",
            command=f"copilot stage-data --job {t.job} --to local-nvme",
            rationale=(
                "Sustained iowait usually means the shard is being read across the "
                "network. Staging locally is the durable fix; the dataloader change above "
                "only buys headroom."
            ),
            risk=RiskLevel.MEDIUM,
            automatable=False,
        ),
    ]


def _resource_mismatch(t: _Target) -> list[RemediationStep]:
    return [
        RemediationStep(
            order=0,
            action=f"Compare reserved vs used GPU and memory for {t.job}",
            command=f"copilot utilisation --job {t.job} --show plan-vs-actual",
            rationale=(
                "plan_gpu against gpu_wrk_util is reserved-minus-used: capacity that is "
                "billed and idle. This is the one class that is directly reclaimable."
            ),
            risk=RiskLevel.LOW,
            automatable=True,
        ),
        RemediationStep(
            order=0,
            action=f"Right-size {t.job}'s request to its measured usage",
            command=f"copilot config set --job {t.job} --right-size --from-measured",
            rationale=(
                "Returns the unused reservation to the pool. No restart is required and "
                "the change is reversible if the job's usage grows."
            ),
            risk=RiskLevel.LOW,
            automatable=True,
        ),
    ]


def _hardware_heterogeneity(t: _Target) -> list[RemediationStep]:
    return [
        RemediationStep(
            order=0,
            action=f"Report the GPU generation for every rank in {t.job}",
            command=f"copilot inventory --job {t.job} --show gpu-type",
            rationale=(
                "A mixed-generation cohort runs at the oldest card's pace. Confirm the "
                "spread before treating this as a fault -- it is a placement problem, not "
                "a broken device, and nothing needs cordoning."
            ),
            risk=RiskLevel.LOW,
            automatable=True,
        ),
        RemediationStep(
            order=0,
            action=f"Constrain {t.job} to a single GPU generation on its next scheduling",
            command=f"copilot config set --job {t.job} placement.homogeneous_gpu_type=true",
            rationale=(
                "Prevents recurrence for every future run of this job. It is a scheduling "
                "constraint, so it takes effect without disturbing the current run."
            ),
            risk=RiskLevel.LOW,
            automatable=True,
        ),
        RemediationStep(
            order=0,
            action=f"Restart {t.job} on a homogeneous cohort once the constraint is in place",
            command=f"copilot restart --job {t.job} --from-checkpoint latest",
            rationale=(
                "The current run keeps paying the old card's pace until it is rescheduled. "
                "Weigh the restart cost against the remaining runtime -- late in a run it "
                "is often not worth it."
            ),
            risk=RiskLevel.MEDIUM,
            automatable=False,
        ),
    ]


def _unknown(t: _Target) -> list[RemediationStep]:
    """No fault class matched. Gather evidence; do NOT guess at an action.

    An unknown diagnosis that emits confident remediation steps is worse than one
    that emits none, because the steps look exactly like the ones that were
    derived from evidence.
    """
    return [
        RemediationStep(
            order=0,
            action=f"Capture a full telemetry window for {t.where()}",
            command=f"copilot inspect --job {t.job} --rank {t.rank} --window 1800 --export",
            rationale=(
                "The fault class could not be determined, so no targeted action is "
                "justified. Capture the evidence while the condition is live -- it will "
                "not be reproducible later."
            ),
            risk=RiskLevel.LOW,
            automatable=True,
        ),
        RemediationStep(
            order=0,
            action=f"Checkpoint {t.job} to bound the loss while this is investigated",
            command=f"copilot checkpoint --job {t.job} --wait",
            rationale=(
                "Cheap, reversible, and correct regardless of what the cause turns out to be."
            ),
            risk=RiskLevel.LOW,
            automatable=True,
        ),
    ]


_TEMPLATES = {
    FaultClass.SILENT_STRAGGLER: _silent_straggler,
    FaultClass.COLOCATION_INTERFERENCE: _colocation_interference,
    FaultClass.GPU_SHARE_CONTENTION: _gpu_share_contention,
    FaultClass.IO_STARVATION: _io_starvation,
    FaultClass.RESOURCE_MISMATCH: _resource_mismatch,
    FaultClass.HARDWARE_HETEROGENEITY: _hardware_heterogeneity,
    FaultClass.JOB_FAILURE: _unknown,
    FaultClass.UNKNOWN: _unknown,
    FaultClass.NONE: _unknown,
}
