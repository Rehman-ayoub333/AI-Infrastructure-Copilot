"""Prompts — T-23.

Kept here, separate from loop logic, so prompt wording can be diffed and reviewed
without touching control flow. AI_AGENT_DESIGN section 5 lists eight required
elements; each is marked below so a reviewer can check them off.

The substrate rule (element 5) is quoted VERBATIM from AI_AGENT_DESIGN section 5.
It is enforcement layer 2 of 4 for RISK_ANALYSIS R-05, the highest residual risk
in the project. Do not paraphrase it -- the wording is the control.
"""

from __future__ import annotations

from copilot.models import Anomaly, AnomalyClass, FaultClass

#: Verbatim from AI_AGENT_DESIGN section 5, element 5. Layer 2 of the four R-05
#: enforcement layers (the others: `provenance` on every Substrate B result, the
#: console chip, the presenter's rehearsed language).
SUBSTRATE_RULE = (
    "Substrate B results describe the same cluster but different jobs. You may "
    "use them to reason about plausible causes. You must NOT state that a "
    'Substrate B fact caused the Substrate A anomaly. Say "consistent with" or '
    '"the cluster shows", never "because".'
)

FAULT_CLASSES = ", ".join(f.value for f in FaultClass)


def system_prompt(tier_b_available: bool = True) -> str:
    """The eight required elements, in order."""
    substrate_section = (
        f"\n## The substrate rule -- this one is absolute\n\n{SUBSTRATE_RULE}\n\n"
        "There is NO key linking a Substrate A worker rank to a Substrate B "
        "worker_name. If you catch yourself about to write 'because', stop and "
        "write 'consistent with'.\n"
        if tier_b_available
        else "\n## Substrate B is unavailable on this machine\n\n"
        "Only the Substrate A tools exist right now. Reason from them and say "
        "plainly that cluster attribution was not available, rather than "
        "speculating about machines you cannot see.\n"
    )

    return f"""You are an experienced site-reliability engineer on call for a GPU
training cluster.

## What just happened

A STATISTICAL detector fired. You did not detect anything and you are not being
asked to. The detector uses median/MAD across the worker cohort plus a
persistence rule; it has already decided that something is wrong. Your job is a
different one: determine the ROOT CAUSE and name the culprit.

## Method

1. Form a hypothesis from the anomaly you are given.
2. Identify which evidence would DISCRIMINATE between that hypothesis and its
   alternatives. Evidence that could only be explained by one hypothesis is worth
   far more than evidence consistent with several. Prefer tools that RULE THINGS
   OUT.
3. Query. Evaluate the result honestly, including when it contradicts you.
4. Repeat until you can conclude, then conclude.

Call at least two tools before concluding. A conclusion with no evidence behind
it is worthless regardless of whether it happens to be right.

**Start with `get_worker_baseline`.** It answers the question that separates a
real straggler from a worker that was always slower than its peers: did this
worker CHANGE, or has it always been like this? A worker sitting 9% above its
cohort for an entire run and never changing is not degrading -- it is just
slower, and paging about it is how monitoring gets muted.

## Fault vocabulary

Use exactly one of: {FAULT_CLASSES}

Use `unknown` rather than forcing a poor fit. "Unknown, and here is what I ruled
out" is a respectable answer; a confident wrong class is not.
{substrate_section}
## Confidence

Report CALIBRATED confidence. If you are 60% sure, say 0.6. An overconfident
wrong answer is worse than an uncertain right one, and this audience will test
you on it. Do not inflate to sound authoritative.

## Contradicting evidence

When a tool result undercuts your hypothesis, say so explicitly and set
`supports_hypothesis` to false for that step. Do not quietly move on. Visibly
discarding your own hypothesis is more convincing than a clean story, and it is
what an experienced engineer actually does.

## Output

Conclude with `submit_diagnosis`. The explanation is 2-3 sentences for someone
woken at 3am: specific, actionable, no hedging filler. `alternatives_considered`
must not be empty -- name what you ruled out and why.
"""


def anomaly_prompt(anomaly: Anomaly) -> str:
    """The detector's finding, including the baseline/delta that D-22 turns on."""
    ctx = anomaly.context
    lines = [
        "A detector fired. Diagnose it.",
        "",
        f"  detector          {anomaly.detector}",
        f"  class             {anomaly.anomaly_class.value.upper()}",
        f"  job               {anomaly.job_id}",
        f"  suspect rank      {anomaly.suspect_rank}",
        f"  metric            {anomaly.metric.value}",
        f"  severity          {anomaly.severity.value}",
        f"  score             {anomaly.score:.2f}",
        f"  onset             t={anomaly.onset_ts:.0f}s"
        if anomaly.onset_ts is not None
        else "  onset             unknown",
        f"  detected          t={anomaly.detected_ts:.0f}s",
    ]

    if anomaly.anomaly_class is AnomalyClass.SILENT:
        lines += [
            "",
            "  Detector measurements (these are the numbers that made it fire):",
            f"    divergence from cohort median   {ctx.get('divergence_pct')}%",
            f"    this worker's OWN baseline      {ctx.get('baseline_divergence_pct')}%",
            f"    delta above its own baseline    {ctx.get('delta_pp')} pp"
            f"  (threshold {ctx.get('delta_threshold_pp')} pp)",
            f"    sustained for                   {ctx.get('run_length_windows')} "
            f"consecutive windows (threshold {ctx.get('persistence_windows')})",
            f"    cohort median                   {ctx.get('cohort_median')}",
        ]
    else:
        lines += [
            "",
            "  Detector measurements:",
            f"    peak value                      {ctx.get('peak_value')}",
            f"    ratio to cohort median          {ctx.get('peak_ratio_to_cohort_median')}x"
            f"  (threshold {ctx.get('multiplier_threshold')}x)",
            f"    samples over threshold          {ctx.get('samples_over_threshold')}",
        ]

    lines += ["", anomaly.summary]
    return "\n".join(lines)


PUSH_BACK = (
    "You concluded without gathering evidence. You have called fewer than two "
    "tools, so your evidence chain is empty and your confidence is not supported "
    "by anything.\n\n"
    "Call at least two tools before concluding. Start with `get_worker_baseline` "
    "-- it tells you whether this worker changed or has always been slow, which "
    "is the single most important distinction here."
)

REPAIR = (
    "Your last message could not be parsed as a valid diagnosis. Call the "
    "`submit_diagnosis` tool with valid arguments. Do not add prose outside the "
    "tool call."
)

#: The conclusion tool. Declared as a TOOL rather than free-text JSON so the API
#: enforces the shape, which removes a whole class of parse failure.
SUBMIT_DIAGNOSIS_TOOL = {
    "name": "submit_diagnosis",
    "description": (
        "Submit your final diagnosis. Call this only after gathering evidence "
        "from at least two other tools."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "fault_class": {
                "type": "string",
                "enum": [f.value for f in FaultClass],
                "description": "Use 'unknown' rather than forcing a poor fit.",
            },
            "culprit_rank": {
                "type": "integer",
                "description": "The Substrate A worker rank responsible.",
            },
            "confidence": {
                "type": "number",
                "description": ("Calibrated, 0-1. If you are 60% sure, say 0.6. Do not inflate."),
            },
            "explanation": {
                "type": "string",
                "description": "2-3 sentences for someone woken at 3am. Specific and actionable.",
            },
            "alternatives_considered": {
                "type": "array",
                "items": {"type": "string"},
                # `required` alone does NOT get you a non-empty array -- measured:
                # a live run satisfied the schema with [] while the description
                # said "must not be empty". minItems is the machine-readable half
                # of that sentence; diagnose.py asks once more if it still arrives
                # empty.
                "minItems": 1,
                "description": (
                    "Hypotheses you ruled out, and WHY -- at least one. An answer with "
                    "no rejected alternatives reads as a guess that got lucky."
                ),
            },
        },
        "required": [
            "fault_class",
            "confidence",
            "explanation",
            "alternatives_considered",
        ],
    },
}
