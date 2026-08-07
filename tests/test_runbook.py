"""Runbook generation tests — T-29.

FT-12 in docs/FEATURES.md. One case per fault class.

The claim this module makes on stage is "we tell you what to type". These tests
are what stop that claim from degrading into "we tell you to investigate the
node", which is the same thing every dashboard already says.
"""

from __future__ import annotations

import re

import pytest

from copilot.config import Settings
from copilot.economics.cost import compute_impact
from copilot.models import (
    Anomaly,
    AnomalyClass,
    CostImpact,
    Diagnosis,
    FaultClass,
    Metric,
    RiskLevel,
    Severity,
)
from copilot.remediate.runbook import VERIFY_FIRST_CONFIDENCE, build_runbook

#: The exact phrasings that make a runbook worthless. Blunt on purpose.
GENERIC = re.compile(r"investigate|check the|look into|as needed|if necessary", re.IGNORECASE)

ACTIONABLE_CLASSES = [
    FaultClass.SILENT_STRAGGLER,
    FaultClass.COLOCATION_INTERFERENCE,
    FaultClass.GPU_SHARE_CONTENTION,
    FaultClass.IO_STARVATION,
    FaultClass.RESOURCE_MISMATCH,
    FaultClass.HARDWARE_HETEROGENEITY,
]


def diagnosis(
    *,
    fault_class: FaultClass = FaultClass.SILENT_STRAGGLER,
    confidence: float = 0.75,
    rank: int | None = 0,
    node: str | None = None,
    device: str | None = None,
) -> Diagnosis:
    return Diagnosis(
        diagnosis_id="diag-persistence-job_1-600-rank0",
        anomaly_id="persistence-job_1-600-rank0",
        created_ts=960.0,
        fault_class=fault_class,
        culprit_rank=rank,
        culprit_node=node,
        culprit_device=device,
        confidence=confidence,
        explanation="Rank 0 changed from its own baseline and held there.",
    )


@pytest.fixture
def impact() -> CostImpact:
    anomaly = Anomaly(
        anomaly_id="persistence-job_1-600-rank0",
        detected_ts=960.0,
        onset_ts=600.0,
        detector="persistence",
        anomaly_class=AnomalyClass.SILENT,
        job_id="job_1",
        suspect_rank=0,
        metric=Metric.ITERATION_TIME_NORM,
        score=0.66,
        severity=Severity.CRITICAL,
        summary="test",
        context={"divergence_pct": 12.25},
    )
    return compute_impact(anomaly, 10, 1200.0, Settings(usd_per_gpu_hour=None))


class TestStepsAreConcrete:
    @pytest.mark.parametrize("fault_class", ACTIONABLE_CLASSES)
    def test_every_command_names_a_real_id(
        self, fault_class: FaultClass, impact: CostImpact
    ) -> None:
        """A command that doesn't name the actual target is a generic suggestion,
        and a judge will read it as the system not really knowing."""
        book = build_runbook(diagnosis(fault_class=fault_class), impact, "job_1")

        assert book.steps, f"{fault_class} produced no steps at all"
        for step in book.steps:
            assert step.command, f"{fault_class}: step {step.order} has no command"
            assert "job_1" in step.command or "rank 0" in step.command, (
                f"{fault_class}: step {step.order} names no real id: {step.command}"
            )

    @pytest.mark.parametrize("fault_class", ACTIONABLE_CLASSES)
    def test_no_step_is_generic(self, fault_class: FaultClass, impact: CostImpact) -> None:
        """Blunt, but it catches the exact failure that undermines the whole
        'we tell you what to type' claim."""
        book = build_runbook(diagnosis(fault_class=fault_class), impact, "job_1")

        assert book.steps, f"{fault_class} produced no steps at all"
        for step in book.steps:
            assert not GENERIC.search(step.action), f"generic action: {step.action}"

    @pytest.mark.parametrize("fault_class", ACTIONABLE_CLASSES)
    def test_every_step_explains_itself(self, fault_class: FaultClass, impact: CostImpact) -> None:
        """An operator being asked to restart a training job at 3am deserves the
        reason on the same screen as the command."""
        book = build_runbook(diagnosis(fault_class=fault_class), impact, "job_1")

        assert book.steps, f"{fault_class} produced no steps at all"
        for step in book.steps:
            assert len(step.rationale) > 40, f"{fault_class}: thin rationale on {step.order}"

    def test_steps_are_numbered_from_one_without_gaps(self, impact: CostImpact) -> None:
        book = build_runbook(diagnosis(), impact, "job_1")

        assert [s.order for s in book.steps] == list(range(1, len(book.steps) + 1))


class TestSafetyInvariants:
    @pytest.mark.parametrize("fault_class", [*ACTIONABLE_CLASSES, FaultClass.UNKNOWN])
    def test_automatable_only_on_low_risk(
        self, fault_class: FaultClass, impact: CostImpact
    ) -> None:
        """Contract invariant. MEDIUM or HIGH + automatable is a bug, not a
        judgement call."""
        book = build_runbook(diagnosis(fault_class=fault_class), impact, "job_1")

        for step in book.steps:
            if step.automatable:
                assert step.risk is RiskLevel.LOW, (
                    f"{fault_class}: step {step.order} is {step.risk} and automatable"
                )

    def test_low_confidence_leads_with_verification(self, impact: CostImpact) -> None:
        """Below 0.5 confidence, step 1 must verify rather than act. Acting on a
        coin flip is how tools permanently lose an operator's trust."""
        book = build_runbook(diagnosis(confidence=0.3), impact, "job_1")

        assert book.steps[0].order == 1
        assert "VERIFY" in book.steps[0].action
        assert book.steps[0].risk is RiskLevel.LOW

    def test_confident_diagnosis_does_not_lead_with_verification(self, impact: CostImpact) -> None:
        """The verify step must be a response to uncertainty, not decoration. If
        it appeared every time it would stop carrying information."""
        book = build_runbook(diagnosis(confidence=0.9), impact, "job_1")

        assert "VERIFY" not in book.steps[0].action

    def test_the_boundary_is_the_documented_one(self, impact: CostImpact) -> None:
        at = build_runbook(diagnosis(confidence=VERIFY_FIRST_CONFIDENCE), impact, "job_1")
        below = build_runbook(diagnosis(confidence=VERIFY_FIRST_CONFIDENCE - 0.01), impact, "job_1")

        assert "VERIFY" not in at.steps[0].action
        assert "VERIFY" in below.steps[0].action


class TestSubstrateDiscipline:
    """R-05: Substrate A has no machine column. A runbook that named a node
    without attribution would be fabricating the one join the architecture says
    does not exist -- and it would look completely convincing."""

    def test_no_node_is_invented_without_attribution(self, impact: CostImpact) -> None:
        book = build_runbook(diagnosis(node=None), impact, "job_1")

        assert book.steps
        for step in book.steps:
            assert "cordon" not in (step.command or "").lower()
            assert "machine None" not in step.action
            assert "None" not in (step.command or "")

    def test_a_node_is_used_when_attribution_supplied_it(self, impact: CostImpact) -> None:
        book = build_runbook(diagnosis(node="m-1934"), impact, "job_1")
        commands = " ".join(s.command or "" for s in book.steps)

        assert "m-1934" in commands

    def test_the_demo_path_still_produces_actions(self, impact: CostImpact) -> None:
        """Substrate A only -- the actual demo. Refusing to name a node must not
        collapse into having nothing to say."""
        book = build_runbook(diagnosis(node=None), impact, "job_1")

        assert len(book.steps) >= 3
        assert any(not s.automatable for s in book.steps)


class TestRunbookShape:
    def test_each_fault_class_produces_a_distinct_runbook(self, impact: CostImpact) -> None:
        titles = set()
        first_actions = set()
        for fault_class in ACTIONABLE_CLASSES:
            book = build_runbook(diagnosis(fault_class=fault_class), impact, "job_1")
            titles.add(book.title)
            first_actions.add(book.steps[0].action)

        assert len(titles) == len(ACTIONABLE_CLASSES)
        assert len(first_actions) == len(ACTIONABLE_CLASSES)

    def test_unknown_gathers_evidence_rather_than_guessing(self, impact: CostImpact) -> None:
        """Confident remediation for an unidentified fault is worse than none,
        because it is indistinguishable from the steps we derived from evidence."""
        book = build_runbook(diagnosis(fault_class=FaultClass.UNKNOWN), impact, "job_1")

        assert book.steps, "even UNKNOWN must gather evidence, not stay silent"
        assert all(s.risk is RiskLevel.LOW for s in book.steps)
        assert not any("restart" in (s.command or "").lower() for s in book.steps)

    def test_savings_come_from_the_cost_model(self, impact: CostImpact) -> None:
        book = build_runbook(diagnosis(), impact, "job_1")

        assert book.estimated_savings_gpu_hours == impact.projected_waste_gpu_hours

    def test_savings_carry_no_dollars_without_a_price(self, impact: CostImpact) -> None:
        book = build_runbook(diagnosis(), impact, "job_1")

        assert book.estimated_savings_usd is None

    def test_runbook_links_back_to_its_diagnosis(self, impact: CostImpact) -> None:
        d = diagnosis()
        book = build_runbook(d, impact, "job_1")

        assert book.diagnosis_id == d.diagnosis_id
        assert book.created_ts == d.created_ts
