"""The diagnosis loop — T-24.

    diagnose(anomaly, store) -> Diagnosis

THIS FUNCTION NEVER RAISES. Every exception, every malformed response that
survives one repair turn, every missing API key becomes a deterministic fallback
diagnosis with `used_fallback=True`. A traceback on stage is worse than any
answer, and the fallback is visibly marked rather than silently substituted.

The agent NEVER detects (S2). It is only ever called with an `Anomaly` that a
statistical detector already produced, and there is no path from user text into
this module at all (S9) -- there is no "ask the agent" box in the product,
deliberately.
"""

from __future__ import annotations

import json
import time
from typing import Any

import structlog

from copilot.agent.fallback import diagnose_fallback
from copilot.agent.prompts import (
    PUSH_BACK,
    REPAIR,
    SUBMIT_DIAGNOSIS_TOOL,
    anomaly_prompt,
    system_prompt,
)
from copilot.agent.tools import ToolRegistry
from copilot.config import Settings, get_settings
from copilot.models import Anomaly, AttributionContext, Diagnosis, Evidence, FaultClass
from copilot.store import Store

log = structlog.get_logger(__name__)

#: AI_AGENT_DESIGN section 4. A conclusion with an empty evidence chain has no
#: credibility and no demo value, so we push back exactly ONCE and then accept
#: whatever comes next. A retry storm on stage is worse than a thin answer.
MIN_TOOL_CALLS = 2
MAX_PUSH_BACKS = 1
MAX_REPAIRS = 1

#: Forced conclusions are capped here. If the model burned its whole budget
#: without concluding, it was not confident -- and this is min() only (S4).
FORCED_CONCLUSION_CONFIDENCE = 0.5


def diagnose(
    anomaly: Anomaly,
    store: Store,
    settings: Settings | None = None,
    attribution: AttributionContext | None = None,
    client: Any = None,
) -> Diagnosis:
    """Diagnose one anomaly. Never raises."""
    s = settings or get_settings()
    started = time.perf_counter()

    if not s.use_llm and client is None:
        return diagnose_fallback(
            anomaly,
            attribution,
            s,
            reason="agent disabled" if not s.agent_enabled else "no API key",
        )

    try:
        return _run_loop(anomaly, store, s, attribution, client, started)
    except Exception as e:
        log.warning(
            "agent.failed_to_fallback",
            anomaly_id=anomaly.anomaly_id,
            error=f"{type(e).__name__}: {e}",
        )
        return diagnose_fallback(anomaly, attribution, s, reason=f"{type(e).__name__}: {e}")


def _client(settings: Settings) -> Any:
    from anthropic import Anthropic

    return Anthropic(api_key=settings.anthropic_api_key)


def _run_loop(
    anomaly: Anomaly,
    store: Store,
    settings: Settings,
    attribution: AttributionContext | None,
    client: Any,
    started: float,
) -> Diagnosis:
    client = client or _client(settings)
    registry = ToolRegistry(store, anomaly.job_id, settings)

    tools = [*registry.schemas(), SUBMIT_DIAGNOSIS_TOOL]
    messages: list[dict[str, Any]] = [{"role": "user", "content": anomaly_prompt(anomaly)}]
    system = system_prompt(tier_b_available=registry.tier_b_available)

    evidence: list[Evidence] = []
    tool_calls = 0
    push_backs = 0
    repairs = 0

    while True:
        response = client.messages.create(
            model=settings.agent_model,
            # Room for thinking AND the response: max_tokens caps their sum, and
            # thinking is ON BY DEFAULT on this model class. 2048 truncated.
            max_tokens=4096,
            # NO `temperature`. AI_AGENT_DESIGN section 2 specifies temperature=0
            # for reproducibility; that parameter is REMOVED on claude-sonnet-5
            # and returns 400 -- measured, not assumed (see section 11 of that
            # doc for the live run that caught it).
            #
            # Reproducibility now rests on the parts we control: the detector is
            # pure statistics and never calls a model, the benchmark scores
            # detector output only, and the agent runs after the fact to explain.
            # No benchmark number depends on this call. That was already the
            # architecture; losing temperature exposes it rather than changing it.
            thinking={"type": "adaptive"},
            system=system,
            tools=tools,
            messages=messages,
        )

        blocks = list(response.content)
        calls = [b for b in blocks if getattr(b, "type", None) == "tool_use"]

        if not calls:
            # No tool call at all. One repair turn, then fall back.
            if repairs < MAX_REPAIRS:
                repairs += 1
                messages.append({"role": "assistant", "content": blocks})
                messages.append({"role": "user", "content": REPAIR})
                continue
            return diagnose_fallback(
                anomaly, attribution, settings, reason="model never called submit_diagnosis"
            )

        submit = next((c for c in calls if c.name == "submit_diagnosis"), None)

        if submit is not None:
            if tool_calls < MIN_TOOL_CALLS and push_backs < MAX_PUSH_BACKS:
                # Exactly one push-back, then we accept whatever comes back.
                push_backs += 1
                log.info("agent.push_back", anomaly_id=anomaly.anomaly_id, tool_calls=tool_calls)
                messages.append({"role": "assistant", "content": blocks})
                messages.append(
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "tool_result",
                                "tool_use_id": submit.id,
                                "content": PUSH_BACK,
                                "is_error": True,
                            }
                        ],
                    }
                )
                continue

            diagnosis = _build_diagnosis(
                anomaly, submit.input, evidence, attribution, settings, forced=False
            )

            if (
                diagnosis is not None
                and not diagnosis.alternatives_considered
                and repairs < MAX_REPAIRS
            ):
                # ASK, DON'T REJECT. An empty alternatives list is a thin answer,
                # not an invalid one -- MEASURED: a live run returned [] despite
                # `required` and a "must not be empty" description. Treating it as
                # a validation failure would throw away a CORRECT diagnosis over a
                # missing field, so we spend one repair turn and then accept
                # whatever comes back, empty or not.
                repairs += 1
                log.info("agent.no_alternatives", anomaly_id=anomaly.anomaly_id)
                messages.append({"role": "assistant", "content": blocks})
                messages.append(
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "tool_result",
                                "tool_use_id": submit.id,
                                "content": (
                                    "alternatives_considered was empty. Name at least one "
                                    "hypothesis you ruled out and why, then resubmit. Keep "
                                    "the rest of your diagnosis as it stands."
                                ),
                                "is_error": True,
                            }
                        ],
                    }
                )
                continue

            if diagnosis is not None:
                log.info(
                    "agent.diagnosed",
                    anomaly_id=anomaly.anomaly_id,
                    fault_class=diagnosis.fault_class.value,
                    confidence=diagnosis.confidence,
                    tool_calls=tool_calls,
                    evidence=len(diagnosis.evidence),
                    elapsed_s=round(time.perf_counter() - started, 2),
                )
                return diagnosis

            if repairs < MAX_REPAIRS:
                repairs += 1
                messages.append({"role": "assistant", "content": blocks})
                messages.append(
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "tool_result",
                                "tool_use_id": submit.id,
                                "content": REPAIR,
                                "is_error": True,
                            }
                        ],
                    }
                )
                continue
            return diagnose_fallback(
                anomaly, attribution, settings, reason="diagnosis failed validation twice"
            )

        # ---- ordinary tool calls -------------------------------------------
        messages.append({"role": "assistant", "content": blocks})
        results = []
        for call in calls:
            result = registry.execute(call.name, dict(call.input))
            tool_calls += 1
            evidence.append(_evidence_from(len(evidence) + 1, call.name, dict(call.input), result))
            results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": call.id,
                    "content": json.dumps(result, default=str),
                    "is_error": not result.get("ok", False),
                }
            )
        messages.append({"role": "user", "content": results})

        if tool_calls >= settings.agent_max_tool_calls:
            # Budget exhausted. AI_AGENT_DESIGN section 4 says FORCE A CONCLUSION
            # from the evidence so far -- not fall back to rules. The first
            # implementation fell back, which threw away eight real tool results
            # and replaced a reasoned answer with a template. MEASURED on the
            # live run: the model batches 2 calls per turn, so it hit 8 calls in
            # 4 turns and never got to conclude at all.
            #
            # One more turn, with tool_choice pinned to submit_diagnosis.
            log.info("agent.budget_exhausted", anomaly_id=anomaly.anomaly_id, tool_calls=tool_calls)
            messages.append(
                {
                    "role": "user",
                    "content": (
                        "You have used your entire tool budget. Conclude now from the "
                        "evidence you have gathered. If it is thin, say so and lower your "
                        "confidence accordingly -- do not overstate it."
                    ),
                }
            )
            final = client.messages.create(
                model=settings.agent_model,
                max_tokens=4096,
                thinking={"type": "adaptive"},
                system=system,
                tools=tools,
                tool_choice={"type": "tool", "name": "submit_diagnosis"},
                messages=messages,
            )
            forced = next(
                (
                    b
                    for b in final.content
                    if getattr(b, "type", None) == "tool_use" and b.name == "submit_diagnosis"
                ),
                None,
            )
            if forced is not None:
                diagnosis = _build_diagnosis(
                    anomaly, forced.input, evidence, attribution, settings, forced=True
                )
                if diagnosis is not None:
                    return diagnosis
            return _forced_conclusion(anomaly, evidence, attribution, settings)


def _evidence_from(step: int, tool: str, query: dict[str, Any], result: dict[str, Any]) -> Evidence:
    """One entry in the chain. This is a DEMO ASSET, so findings stay short."""
    if not result.get("ok", False):
        return Evidence(
            step=step,
            tool=tool,
            query=query,
            finding=f"Query failed: {result.get('error', 'unknown error')}",
            supports_hypothesis=False,
        )

    data = result.get("data", {})
    finding = _summarise(tool, data)
    if result.get("substrate") == "B":
        finding += " (cluster context -- consistent with, not linked to, this anomaly)"
    return Evidence(step=step, tool=tool, query=query, finding=finding, supports_hypothesis=True)


def _summarise(tool: str, data: dict[str, Any]) -> str:
    """One short sentence. Long findings are unreadable at 10 metres."""
    if tool == "get_worker_baseline":
        # These keys must match ToolRegistry._tool_get_worker_baseline. They did
        # NOT after that tool was rewritten to run the real detector, and the
        # evidence chain rendered "now None%, delta Nonepp" on the hero case --
        # on the slide that is supposed to show our reasoning. A demo asset with
        # None in it is worse than no slide. test_agent.py pins them now.
        if data.get("baseline_divergence_pct") is None:
            return f"Rank {data.get('rank')}: {data.get('interpretation')}"
        verdict = (
            "CHANGED from its own baseline"
            if data.get("changed_from_own_baseline")
            else "no sustained change from its own baseline"
        )
        return (
            f"Rank {data.get('rank')}: baseline {data.get('baseline_divergence_pct')}%, "
            f"peak {data.get('peak_divergence_pct')}%, longest run "
            f"{data.get('longest_consecutive_run_windows')}/"
            f"{data.get('persistence_windows_required')} consecutive windows over both "
            f"gates -- {verdict}."
        )
    if tool == "compare_workers":
        workers = data.get("workers", [])
        worst = max(workers, key=lambda w: w["divergence_pct"], default=None)
        return (
            f"Cohort median {data.get('cohort_median')}; most divergent is rank "
            f"{worst['rank']} at {worst['divergence_pct']}%."
            if worst
            else "No workers returned."
        )
    if tool == "get_worker_timeline":
        return (
            f"Rank {data.get('rank')}: {data.get('n_samples')} samples "
            f"({data.get('downsampled_to')} shown) of worker vs cohort median."
        )
    if "scope" in data:
        bits = [f"{k}={v}" for k, v in list(data.items())[1:4]]
        return f"Cluster-wide: {', '.join(bits)}."
    return "; ".join(f"{k}={v}" for k, v in list(data.items())[:3]) or "No data."


def _build_diagnosis(
    anomaly: Anomaly,
    payload: dict[str, Any],
    evidence: list[Evidence],
    attribution: AttributionContext | None,
    settings: Settings,
    forced: bool,
) -> Diagnosis | None:
    """Validate the model's conclusion. Returns None when it does not survive."""
    try:
        fault = FaultClass(str(payload.get("fault_class", "unknown")))
    except ValueError:
        return None

    try:
        confidence = float(payload.get("confidence", 0.0))
    except (TypeError, ValueError):
        return None
    if not 0.0 <= confidence <= 1.0:
        return None

    explanation = str(payload.get("explanation", "")).strip()
    if not explanation:
        return None

    alternatives = [str(a) for a in payload.get("alternatives_considered", []) if str(a).strip()]

    # CONFIDENCE IS NEVER POST-PROCESSED UPWARD (S4). Only min(), never max().
    if forced:
        confidence = min(confidence, FORCED_CONCLUSION_CONFIDENCE)
    if not evidence:
        confidence = min(confidence, 0.4)

    rank = payload.get("culprit_rank")
    return Diagnosis(
        diagnosis_id=f"diag-{anomaly.anomaly_id}",
        anomaly_id=anomaly.anomaly_id,
        created_ts=anomaly.detected_ts,
        fault_class=fault,
        culprit_rank=anomaly.suspect_rank if rank is None else int(rank),
        culprit_node=None if attribution is None else attribution.machine,
        culprit_device=None if attribution is None else attribution.gpu_name,
        confidence=confidence,
        explanation=explanation,
        evidence=evidence,
        alternatives_considered=alternatives,
        used_fallback=False,
    )


def _forced_conclusion(
    anomaly: Anomaly,
    evidence: list[Evidence],
    attribution: AttributionContext | None,
    settings: Settings,
) -> Diagnosis:
    """Budget exhausted without a conclusion. Keep the evidence we paid for."""
    diagnosis = diagnose_fallback(
        anomaly, attribution, settings, reason="tool-call budget exhausted"
    )
    return diagnosis.model_copy(
        update={
            "evidence": evidence or diagnosis.evidence,
            "confidence": min(diagnosis.confidence, FORCED_CONCLUSION_CONFIDENCE),
        }
    )
