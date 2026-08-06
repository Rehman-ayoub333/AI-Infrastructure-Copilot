"""Deterministic fallback diagnosis — T-25.

Used when the agent is disabled, there is no API key, or ANYTHING fails. Pure
rules, no network, no randomness, so it produces the same answer every time.

This path is not a degraded afterthought -- it is the reason the demo survives
dead venue wifi, and it is the cheapest insurance in the project. Rehearse it:
`make demo-offline`.

`used_fallback=True` is surfaced as a visible OFFLINE chip (S8). It is never
hidden. Confidence is capped so it cannot masquerade as the agent's certainty,
and a visible confidence drop is an honest signal rather than a weakness.
"""

from __future__ import annotations

import structlog

from copilot.config import Settings, get_settings
from copilot.models import (
    Anomaly,
    AnomalyClass,
    AttributionContext,
    Diagnosis,
    Evidence,
    FaultClass,
)

log = structlog.get_logger(__name__)

#: AI_AGENT_DESIGN section 7. The fallback must not pretend to the agent's
#: certainty; every confidence below is <= this and clamped again on the way out.
MAX_FALLBACK_CONFIDENCE = 0.6

#: Above this many co-located workers, host oversubscription is the leading
#: plausible cause. MEASURED: the cluster-wide median is ~9 co-located workers,
#: so 16 is comfortably into the tail rather than an arbitrary round number.
COLOCATION_BUSY = 16.0

#: machine_cpu_iowait above this is I/O pressure rather than noise. The cluster
#: median is ~0.0, so any sustained non-trivial value is unusual.
IOWAIT_HIGH = 0.05


def diagnose_fallback(
    anomaly: Anomaly,
    context: AttributionContext | None = None,
    settings: Settings | None = None,
    reason: str = "agent unavailable",
) -> Diagnosis:
    """Rule-based diagnosis. NEVER raises, always returns a valid Diagnosis."""
    s = settings or get_settings()
    evidence: list[Evidence] = []
    alternatives: list[str] = []

    ctx = anomaly.context
    divergence = ctx.get("divergence_pct")
    baseline = ctx.get("baseline_divergence_pct")
    delta = ctx.get("delta_pp")

    # Evidence step 1 is always the detector's own measurement. Even offline the
    # chain is populated, because an empty chain has no demo value.
    if anomaly.anomaly_class is AnomalyClass.SILENT:
        evidence.append(
            Evidence(
                step=1,
                tool="detector:persistence",
                query={"rank": anomaly.suspect_rank, "job_id": anomaly.job_id},
                finding=(
                    f"Rank {anomaly.suspect_rank} is {divergence}% above the cohort median, "
                    f"{delta}pp above its own baseline of {baseline}%, sustained "
                    f"{ctx.get('run_length_windows')} consecutive windows."
                ),
                supports_hypothesis=True,
            )
        )
    else:
        evidence.append(
            Evidence(
                step=1,
                tool="detector:persistence",
                query={"rank": anomaly.suspect_rank, "job_id": anomaly.job_id},
                finding=(
                    f"Rank {anomaly.suspect_rank} spiked to "
                    f"{ctx.get('peak_ratio_to_cohort_median')}x the cohort median -- a "
                    f"transient, not a sustained degradation."
                ),
                supports_hypothesis=True,
            )
        )

    fault = FaultClass.SILENT_STRAGGLER
    confidence = 0.45

    if anomaly.anomaly_class is AnomalyClass.LOUD:
        fault = FaultClass.SILENT_STRAGGLER
        confidence = 0.5
        alternatives.append(
            "Sustained degradation -- ruled out: the excursion is transient and the "
            "worker returns to cohort parity."
        )
    elif context is not None:
        # Substrate B is available. Order matters: most specific signal first.
        if context.colocated_workers >= COLOCATION_BUSY:
            fault = FaultClass.COLOCATION_INTERFERENCE
            confidence = 0.55
        elif (
            context.plan_gpu_pct is not None
            and context.plan_gpu_pct < 100
            and (context.gpu_sharing_peers)
        ):
            fault = FaultClass.GPU_SHARE_CONTENTION
            confidence = 0.55
        elif context.machine_cpu_iowait >= IOWAIT_HIGH:
            fault = FaultClass.IO_STARVATION
            confidence = 0.5
        elif context.gpu_type == "MISC":
            fault = FaultClass.HARDWARE_HETEROGENEITY
            confidence = 0.5

        evidence.append(
            Evidence(
                step=2,
                tool="attribution:cluster_context",
                query={"provenance": context.provenance},
                finding=(
                    f"Cluster context: {context.colocated_workers:.0f} co-located workers, "
                    f"load_1 {context.machine_load_1:.1f}, iowait "
                    f"{context.machine_cpu_iowait:.3f}, {context.gpu_type} hardware. "
                    f"CONSISTENT WITH the observed slowdown; not linked to it."
                ),
                supports_hypothesis=fault is not FaultClass.SILENT_STRAGGLER,
            )
        )
        alternatives.append(
            "Attribution to a specific machine -- NOT claimed: Substrate A and B share "
            "no join key, so this is cluster context, not causation."
        )
    else:
        # No Substrate B. Say so rather than speculating about invisible machines.
        evidence.append(
            Evidence(
                step=2,
                tool="attribution:unavailable",
                query={},
                finding=(
                    "Cluster attribution was not available on this machine, so no "
                    "co-location, GPU-sharing or hardware evidence could be gathered."
                ),
                supports_hypothesis=False,
            )
        )
        alternatives.append(
            "Co-location, GPU sharing and hardware heterogeneity -- NOT ruled out: "
            "Substrate B attribution was unavailable, so they were never tested."
        )

    if anomaly.anomaly_class is AnomalyClass.SILENT:
        alternatives.append(
            "A worker that was always slow -- ruled out by the detector: this one "
            f"moved {delta}pp from its OWN baseline, which is what makes it a change "
            "rather than a characteristic."
        )

    # min() ONLY, never max() (S4). Confidence is never post-processed upward.
    confidence = min(confidence, MAX_FALLBACK_CONFIDENCE)

    log.info(
        "agent.fallback",
        anomaly_id=anomaly.anomaly_id,
        fault_class=fault.value,
        confidence=confidence,
        reason=reason,
        had_attribution=context is not None,
    )

    return Diagnosis(
        diagnosis_id=f"diag-{anomaly.anomaly_id}",
        anomaly_id=anomaly.anomaly_id,
        created_ts=anomaly.detected_ts,
        fault_class=fault,
        culprit_rank=anomaly.suspect_rank,
        culprit_node=None if context is None else context.machine,
        culprit_device=None if context is None else context.gpu_name,
        confidence=confidence,
        explanation=_explanation(anomaly, fault, context, s),
        evidence=evidence,
        alternatives_considered=alternatives,
        used_fallback=True,
    )


def _explanation(
    anomaly: Anomaly,
    fault: FaultClass,
    context: AttributionContext | None,
    settings: Settings,
) -> str:
    ctx = anomaly.context
    rank = anomaly.suspect_rank

    if anomaly.anomaly_class is AnomalyClass.LOUD:
        return (
            f"Rank {rank} spiked to {ctx.get('peak_ratio_to_cohort_median')}x the cohort "
            f"median at t={anomaly.onset_ts:.0f}s and recovered. This is a transient, "
            "which threshold alerting also catches; it is unlikely to need action unless "
            "it recurs. Rule-based diagnosis (offline) -- no agent reasoning was applied."
        )

    detail = {
        FaultClass.COLOCATION_INTERFERENCE: (
            "The cluster shows heavily co-located hosts, which is consistent with "
            "contention for host resources."
        ),
        FaultClass.GPU_SHARE_CONTENTION: (
            "The cluster shows fractional GPU requests with co-tenants on the same "
            "device, consistent with GPU-share contention."
        ),
        FaultClass.IO_STARVATION: (
            "The cluster shows elevated I/O wait, consistent with an I/O-bound rather "
            "than compute-bound slowdown."
        ),
        FaultClass.HARDWARE_HETEROGENEITY: (
            "The cluster shows older-generation hardware in use, consistent with a "
            "slower worker on a weaker device."
        ),
    }.get(fault, "No corroborating cluster signal was found.")

    return (
        f"Rank {rank} diverged {ctx.get('delta_pp')}pp from its own baseline of "
        f"{ctx.get('baseline_divergence_pct')}% and held there for "
        f"{ctx.get('run_length_windows')} consecutive windows, so it changed rather "
        f"than having always been slow. {detail} Rule-based diagnosis (offline) -- "
        "no agent reasoning was applied, and confidence is capped accordingly."
    )
