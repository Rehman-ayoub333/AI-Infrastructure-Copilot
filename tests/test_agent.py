"""Agent tests — T-26.

Everything here runs against a SCRIPTED client. No network, no API key, no
`@pytest.mark.llm`. The loop's contract is about control flow -- minimum tool
calls, one push-back, one repair, never raising -- and control flow is exactly
what a real model would make non-deterministic.

The safety constraints from AI_AGENT_DESIGN section 6 are tested as behaviour,
not as documentation.
"""

from __future__ import annotations

from typing import Any

import pytest

from copilot.agent.diagnose import MIN_TOOL_CALLS, diagnose
from copilot.agent.fallback import MAX_FALLBACK_CONFIDENCE, diagnose_fallback
from copilot.agent.prompts import SUBSTRATE_RULE, anomaly_prompt, system_prompt
from copilot.agent.tools import SUBSTRATE_B_TOOLS, ToolRegistry
from copilot.config import Settings
from copilot.models import (
    TIER_B_PROVENANCE,
    Anomaly,
    AnomalyClass,
    AttributionContext,
    Metric,
    Severity,
    TelemetrySample,
)
from copilot.store import Store

# --------------------------------------------------------------- scripted client


class Block:
    """A content block from the API: either text or a tool_use."""

    def __init__(self, type_: str, name: str = "", input_: dict | None = None, id_: str = "t1"):
        self.type = type_
        self.name = name
        self.input = input_ or {}
        self.id = id_


class Response:
    def __init__(self, blocks: list[Block]):
        self.content = blocks


class ScriptedClient:
    """Replays a fixed list of responses and records what it was asked."""

    def __init__(self, script: list[Response | Exception]):
        self.script = list(script)
        self.calls: list[dict[str, Any]] = []
        self.messages = type("M", (), {"create": self._create})()

    def _create(self, **kwargs: Any) -> Response:
        self.calls.append(kwargs)
        if not self.script:
            raise AssertionError("scripted client exhausted -- the loop asked for more turns")
        nxt = self.script.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt


def tool_use(name: str, **args: Any) -> Block:
    return Block("tool_use", name, args, id_=f"id-{name}")


def submit(**args: Any) -> Block:
    payload = {
        "fault_class": "silent_straggler",
        "confidence": 0.7,
        "explanation": "Rank 0 changed from its own baseline and held there.",
        "alternatives_considered": ["always-slow worker -- ruled out by the delta"],
    }
    payload.update(args)
    return Block("tool_use", "submit_diagnosis", payload, id_="id-submit")


# ------------------------------------------------------------------- fixtures


@pytest.fixture
def anomaly() -> Anomaly:
    return Anomaly(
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
        summary="SILENT straggler: rank 0 is 12.3% above the cohort median",
        context={
            "divergence_pct": 12.3,
            "baseline_divergence_pct": 5.64,
            "delta_pp": 6.6,
            "delta_threshold_pp": 5.0,
            "run_length_windows": 3,
            "persistence_windows": 3,
            "cohort_median": 430.0,
        },
    )


@pytest.fixture
def loud_anomaly(anomaly: Anomaly) -> Anomaly:
    return anomaly.model_copy(
        update={
            "anomaly_class": AnomalyClass.LOUD,
            "suspect_rank": 6,
            "context": {
                "peak_value": 1000.0,
                "peak_ratio_to_cohort_median": 2.35,
                "samples_over_threshold": 6,
                "multiplier_threshold": 1.5,
            },
        }
    )


@pytest.fixture
def store() -> Store:
    s = Store(":memory:")
    samples = [
        TelemetrySample(
            ts=float(t),
            node_id=f"job_1:rank-{r}",
            rank=r,
            job_id="job_1",
            metric=Metric.ITERATION_TIME_NORM,
            value=450.0 * (1.10 if r == 0 else 1.0) + (t % 7),
        )
        for r in range(10)
        for t in range(0, 240, 10)
    ]
    s.insert_samples(samples)
    yield s
    s.close()


@pytest.fixture
def settings() -> Settings:
    """An enabled agent with a dummy key, so the loop runs rather than falling
    back before it starts. The scripted client means no request is ever sent."""
    return Settings(anthropic_api_key="test-key-not-used", agent_enabled=True)


@pytest.fixture
def attribution() -> AttributionContext:
    return AttributionContext(
        worker_name="w-abc",
        machine="m-123",
        gpu_name="/dev/nvidia0",
        colocated_workers=18.0,
        machine_load_1=44.0,
        machine_cpu_iowait=0.001,
        machine_gpu_pct=60.0,
        plan_gpu_pct=50.0,
        gpu_wrk_util_pct=13.0,
        gpu_type="MISC",
        cap_gpu=8,
    )


# ------------------------------------------------------------------- the loop


class TestDiagnosisLoop:
    def test_makes_at_least_two_tool_calls(
        self, anomaly: Anomaly, store: Store, settings: Settings
    ) -> None:
        client = ScriptedClient(
            [
                Response([tool_use("get_worker_baseline", rank=0)]),
                Response([tool_use("compare_workers")]),
                Response([submit()]),
            ]
        )
        result = diagnose(anomaly, store, settings, client=client)

        assert result.used_fallback is False
        assert len(result.evidence) >= MIN_TOOL_CALLS

    def test_pushes_back_once_when_concluding_too_early(
        self, anomaly: Anomaly, store: Store, settings: Settings
    ) -> None:
        """A conclusion with an empty evidence chain has no credibility and no
        demo value."""
        client = ScriptedClient(
            [
                Response([submit()]),  # premature
                Response([tool_use("get_worker_baseline", rank=0)]),
                Response([tool_use("compare_workers")]),
                Response([submit()]),
            ]
        )
        result = diagnose(anomaly, store, settings, client=client)

        assert len(result.evidence) == 2
        assert result.used_fallback is False

    def test_pushes_back_only_once(
        self, anomaly: Anomaly, store: Store, settings: Settings
    ) -> None:
        """A retry storm on stage is worse than a thin answer. After one
        push-back we accept whatever comes next."""
        client = ScriptedClient([Response([submit()]), Response([submit()])])
        result = diagnose(anomaly, store, settings, client=client)

        assert result.used_fallback is False
        # Accepted with no evidence, so confidence is capped down, never up.
        assert result.confidence <= 0.4

    def test_populates_evidence_chain(
        self, anomaly: Anomaly, store: Store, settings: Settings
    ) -> None:
        client = ScriptedClient(
            [
                Response([tool_use("get_worker_baseline", rank=0)]),
                Response([tool_use("get_worker_timeline", rank=0)]),
                Response([submit()]),
            ]
        )
        result = diagnose(anomaly, store, settings, client=client)

        assert [e.step for e in result.evidence] == [1, 2]
        assert result.evidence[0].tool == "get_worker_baseline"
        assert "baseline" in result.evidence[0].finding.lower()
        assert all(e.finding for e in result.evidence)

    def test_respects_max_tool_calls(
        self, anomaly: Anomaly, store: Store, settings: Settings
    ) -> None:
        capped = settings.model_copy(update={"agent_max_tool_calls": 3})
        client = ScriptedClient([Response([tool_use("compare_workers")]) for _ in range(10)])

        result = diagnose(anomaly, store, capped, client=client)

        assert len(client.calls) <= 4
        assert result.confidence <= 0.5  # forced conclusions are capped

    def test_tool_failure_does_not_kill_the_loop(
        self, anomaly: Anomaly, store: Store, settings: Settings
    ) -> None:
        """The model should be able to recover and try something else."""
        client = ScriptedClient(
            [
                Response([tool_use("no_such_tool")]),
                Response([tool_use("get_worker_baseline", rank=0)]),
                Response([submit()]),
            ]
        )
        result = diagnose(anomaly, store, settings, client=client)

        assert result.used_fallback is False
        assert result.evidence[0].supports_hypothesis is False
        assert "failed" in result.evidence[0].finding.lower()

    def test_temperature_is_never_sent(
        self, anomaly: Anomaly, store: Store, settings: Settings
    ) -> None:
        """`temperature` is REMOVED on claude-sonnet-5 and returns a 400.

        This asserted `temperature == 0` until the live run proved
        AI_AGENT_DESIGN section 2 wrong: the parameter no longer exists on this
        model class, and every request carrying it fails. See section 11.
        """
        client = ScriptedClient(
            [
                Response([tool_use("compare_workers")]),
                Response([tool_use("compare_workers")]),
                Response([submit()]),
            ]
        )
        diagnose(anomaly, store, settings, client=client)

        assert client.calls
        for call in client.calls:
            assert "temperature" not in call
            assert "top_p" not in call
            assert "top_k" not in call


class TestNeverRaises:
    @pytest.mark.parametrize(
        "failure",
        [
            RuntimeError("connection reset"),
            TimeoutError("read timeout"),
            ValueError("garbage response"),
        ],
        ids=["connection", "timeout", "garbage"],
    )
    def test_any_exception_becomes_a_fallback(
        self, anomaly: Anomaly, store: Store, settings: Settings, failure: Exception
    ) -> None:
        result = diagnose(anomaly, store, settings, client=ScriptedClient([failure]))

        assert result.used_fallback is True
        assert result.confidence <= MAX_FALLBACK_CONFIDENCE
        assert result.explanation

    def test_malformed_conclusion_gets_one_repair_then_falls_back(
        self, anomaly: Anomaly, store: Store, settings: Settings
    ) -> None:
        bad = submit(fault_class="not_a_real_class")
        client = ScriptedClient(
            [
                Response([tool_use("compare_workers")]),
                Response([tool_use("compare_workers")]),
                Response([bad]),
                Response([bad]),  # repair also fails
            ]
        )
        result = diagnose(anomaly, store, settings, client=client)

        assert result.used_fallback is True

    def test_repair_turn_can_succeed(
        self, anomaly: Anomaly, store: Store, settings: Settings
    ) -> None:
        client = ScriptedClient(
            [
                Response([tool_use("compare_workers")]),
                Response([tool_use("compare_workers")]),
                Response([submit(confidence=99.0)]),  # out of range
                Response([submit(confidence=0.62)]),
            ]
        )
        result = diagnose(anomaly, store, settings, client=client)

        assert result.used_fallback is False
        assert result.confidence == pytest.approx(0.62)

    def test_no_api_key_falls_back_without_calling_out(
        self, anomaly: Anomaly, store: Store
    ) -> None:
        result = diagnose(anomaly, store, Settings(anthropic_api_key=""))

        assert result.used_fallback is True

    def test_agent_disabled_falls_back(self, anomaly: Anomaly, store: Store) -> None:
        offline = Settings(anthropic_api_key="k", agent_enabled=False)

        assert diagnose(anomaly, store, offline).used_fallback is True


class TestConfidenceIsNeverInflated:
    def test_forced_conclusion_is_capped(
        self, anomaly: Anomaly, store: Store, settings: Settings
    ) -> None:
        capped = settings.model_copy(update={"agent_max_tool_calls": 2})
        client = ScriptedClient([Response([tool_use("compare_workers")]) for _ in range(6)])

        assert diagnose(anomaly, store, capped, client=client).confidence <= 0.5

    def test_model_confidence_is_passed_through_not_raised(
        self, anomaly: Anomaly, store: Store, settings: Settings
    ) -> None:
        """S4: min() only, never max(). A low confidence stays low."""
        client = ScriptedClient(
            [
                Response([tool_use("compare_workers")]),
                Response([tool_use("compare_workers")]),
                Response([submit(confidence=0.25)]),
            ]
        )

        assert diagnose(anomaly, store, settings, client=client).confidence == pytest.approx(0.25)


class TestFallback:
    def test_valid_diagnosis_for_silent(self, anomaly: Anomaly) -> None:
        d = diagnose_fallback(anomaly)

        assert d.evidence
        assert d.alternatives_considered
        assert d.used_fallback is True
        assert d.confidence <= MAX_FALLBACK_CONFIDENCE

    def test_valid_diagnosis_for_loud(self, loud_anomaly: Anomaly) -> None:
        d = diagnose_fallback(loud_anomaly)

        assert d.evidence
        assert d.confidence <= MAX_FALLBACK_CONFIDENCE
        assert "transient" in d.explanation.lower()

    def test_uses_attribution_when_present(
        self, anomaly: Anomaly, attribution: AttributionContext
    ) -> None:
        d = diagnose_fallback(anomaly, attribution)

        assert d.fault_class.value == "colocation_interference"
        assert d.culprit_node == "m-123"

    def test_says_so_when_attribution_is_absent(self, anomaly: Anomaly) -> None:
        """Rather than speculating about machines it cannot see."""
        d = diagnose_fallback(anomaly, None)

        unavailable = [e for e in d.evidence if "unavailable" in e.tool]
        assert unavailable
        assert unavailable[0].supports_hypothesis is False
        assert any("NOT ruled out" in a for a in d.alternatives_considered)

    def test_is_deterministic(self, anomaly: Anomaly, attribution: AttributionContext) -> None:
        first = diagnose_fallback(anomaly, attribution)
        second = diagnose_fallback(anomaly, attribution)

        assert first.model_dump() == second.model_dump()

    def test_never_asserts_causation(
        self, anomaly: Anomaly, attribution: AttributionContext
    ) -> None:
        """R-05. The fallback writes prose too, so it is bound by the same rule."""
        d = diagnose_fallback(anomaly, attribution)
        text = " ".join([d.explanation, *(e.finding for e in d.evidence)]).lower()

        assert "because" not in text
        assert "consistent with" in text


class TestSafetyConstraints:
    def test_system_prompt_contains_the_substrate_rule_verbatim(self) -> None:
        """R-05 enforcement layer 2. The wording IS the control -- a paraphrase
        is a weaker control that looks identical in review."""
        assert SUBSTRATE_RULE in system_prompt(tier_b_available=True)

    def test_system_prompt_forbids_because(self) -> None:
        prompt = system_prompt(tier_b_available=True)

        assert 'never "because"' in prompt
        assert "consistent with" in prompt

    def test_system_prompt_says_the_agent_did_not_detect(self) -> None:
        """S2. The model must not think detection is its job."""
        prompt = system_prompt().lower()

        assert "you did not detect" in prompt

    def test_system_prompt_points_at_the_baseline_tool(self) -> None:
        """T3 is the tool that answers the D-22 question; the agent should reach
        for it early."""
        assert "get_worker_baseline" in system_prompt()

    def test_system_prompt_adapts_when_substrate_b_is_absent(self) -> None:
        prompt = system_prompt(tier_b_available=False)

        assert SUBSTRATE_RULE not in prompt
        assert "not available" in prompt.lower()

    def test_no_write_tool_exists(self, store: Store, settings: Settings) -> None:
        """S3: read-only by construction."""
        names = {t["name"] for t in ToolRegistry(store, "job_1", settings=settings).schemas()}
        forbidden = {"execute", "run", "cordon", "restart", "kill", "drain", "write", "delete"}

        # A registry returning NO tools would satisfy both assertions below.
        assert names, "no tools at all -- the read-only claim would be vacuous"
        assert not (names & forbidden)
        assert all(not n.startswith(("set_", "update_", "delete_")) for n in names)

    def test_anomaly_prompt_carries_baseline_and_delta(self, anomaly: Anomaly) -> None:
        """Without these the model cannot reason about D-22 at all."""
        prompt = anomaly_prompt(anomaly)

        assert "5.64" in prompt
        assert "6.6" in prompt
        assert "OWN baseline" in prompt


class TestTools:
    def test_substrate_a_tools_always_available(self, store: Store, settings: Settings) -> None:
        names = {t["name"] for t in ToolRegistry(store, "job_1", settings=settings).schemas()}

        assert {"compare_workers", "get_worker_timeline", "get_worker_baseline"} <= names

    def test_baseline_tool_abstains_when_no_baseline_exists(
        self, store: Store, settings: Settings
    ) -> None:
        """The D-22 question is now answered by the detector itself.

        This fixture holds 240s -- two 120s windows, against a 5-window baseline
        requirement -- so no baseline can be established. The tool must SAY that
        and return no verdict, rather than computing an opinion from too little
        data. Abstaining is a real answer; guessing quietly is not.

        The positive half of this behaviour cannot be tested on a synthetic store
        at all, because the tool's verdict IS the detector's verdict now. It is
        pinned on real data across all four jobs, every worker, by
        test_acceptance_real_data.py::TestToolAgreesWithDetector.
        """
        data = ToolRegistry(store, "job_1", settings).execute("get_worker_baseline", {"rank": 0})[
            "data"
        ]

        assert data["baseline_divergence_pct"] is None
        assert data["changed_from_own_baseline"] is False
        assert "no verdict is possible" in data["interpretation"]

    def test_unknown_tool_returns_error_not_raises(self, store: Store, settings: Settings) -> None:
        result = ToolRegistry(store, "job_1", settings=settings).execute("nope", {})

        assert result["ok"] is False
        assert "unknown tool" in result["error"]

    def test_bad_arguments_return_error_not_raises(self, store: Store, settings: Settings) -> None:
        result = ToolRegistry(store, "job_1", settings=settings).execute(
            "get_worker_baseline", {"wrong": 1}
        )

        assert result["ok"] is False

    def test_missing_rank_returns_error(self, store: Store, settings: Settings) -> None:
        result = ToolRegistry(store, "job_1", settings=settings).execute(
            "get_worker_baseline", {"rank": 99}
        )

        assert result["ok"] is False

    def test_timeline_is_downsampled(self, store: Store, settings: Settings) -> None:
        """~800 token budget. An agent that spends its context on raw rows is
        useless."""
        result = ToolRegistry(store, "job_1", settings=settings).execute(
            "get_worker_timeline", {"rank": 0}
        )

        assert result["ok"] is True
        assert len(result["data"]["series"]) <= 40

    def test_substrate_a_results_carry_no_tier_b_provenance(
        self, store: Store, settings: Settings
    ) -> None:
        """Tagging Substrate A with a Substrate B caveat would be as misleading
        as the reverse."""
        result = ToolRegistry(store, "job_1", settings=settings).execute("compare_workers", {})

        assert result["substrate"] == "A"
        assert "provenance" not in result

    def test_all_eight_tools_offered_when_attribution_is_present(
        self, store: Store, settings: Settings
    ) -> None:
        """With Substrate B available the agent gets all 8 tools. Without this
        test every other agent test runs in the degraded 3-tool mode and the
        Substrate B schema would never be exercised at all."""
        store.raw(
            "CREATE TABLE attribution AS SELECT 'w' AS worker_name, 'm' AS machine, "
            "1.0 AS machine_num_worker, 1.0 AS machine_load_1, 0.0 AS machine_cpu_iowait, "
            "1.0 AS machine_gpu, 50.0 AS plan_gpu, 10.0 AS gpu_wrk_util"
        )
        registry = ToolRegistry(store, "job_1", settings=settings)
        names = {t["name"] for t in registry.schemas()}

        assert registry.tier_b_available is True
        assert set(SUBSTRATE_B_TOOLS) <= names
        assert len(names) == 8

    def test_substrate_b_results_carry_the_caveat_the_model_sees(
        self, store: Store, settings: Settings
    ) -> None:
        """R-05 layer 1, asserted on a real tool result rather than the helper."""
        store.raw(
            "CREATE TABLE attribution AS SELECT 'w' AS worker_name, 'm' AS machine, "
            "9.0 AS machine_num_worker, 2.0 AS machine_load_1, 0.01 AS machine_cpu_iowait, "
            "50.0 AS machine_gpu, 50.0 AS plan_gpu, 10.0 AS gpu_wrk_util"
        )
        result = ToolRegistry(store, "job_1", settings=settings).execute("get_machine_context", {})

        assert result["ok"] is True
        assert result["provenance"] == TIER_B_PROVENANCE
        assert "no join key" in result["caveat"].lower()

    def test_substrate_b_tools_degrade_when_attribution_absent(
        self, store: Store, tmp_path
    ) -> None:
        """A clean clone has no attribution. The tools must be absent from the
        schema rather than present and failing."""
        bare = Settings(
            data_dir=tmp_path / "data",
            db_path=tmp_path / "data" / "x.duckdb",
            clusterdata_dir=tmp_path / "none",
            anthropic_api_key="k",
        )
        registry = ToolRegistry(store, "job_1", settings=bare)
        names = {t["name"] for t in registry.schemas()}

        assert registry.tier_b_available is False
        assert not (names & set(SUBSTRATE_B_TOOLS))

        result = registry.execute("get_machine_context", {})
        assert result["ok"] is False
        assert "not built" in result["error"]

    def test_diagnosis_still_produced_without_substrate_b(
        self, anomaly: Anomaly, store: Store, tmp_path
    ) -> None:
        """The demo must run on a machine that never built attribution."""
        bare = Settings(
            data_dir=tmp_path / "data",
            db_path=tmp_path / "data" / "x.duckdb",
            clusterdata_dir=tmp_path / "none",
            anthropic_api_key="k",
        )
        client = ScriptedClient(
            [
                Response([tool_use("get_worker_baseline", rank=0)]),
                Response([tool_use("compare_workers")]),
                Response([submit()]),
            ]
        )
        result = diagnose(anomaly, store, bare, client=client)

        assert result.used_fallback is False
        assert len(result.evidence) == 2


class TestAlternativesAreAskedForOnce:
    """MEASURED on a live run: the model submitted `alternatives_considered: []`
    even though the field is `required` and its description said "must not be
    empty". `required` constrains presence, not length."""

    def test_empty_alternatives_triggers_one_more_ask(
        self, anomaly: Anomaly, store: Store, settings: Settings
    ) -> None:
        client = ScriptedClient(
            [
                Response([tool_use("get_worker_baseline", rank=0)]),
                Response([tool_use("compare_workers")]),
                Response([submit(alternatives_considered=[])]),
                Response([submit(alternatives_considered=["always-slow -- ruled out by delta"])]),
            ]
        )
        result = diagnose(anomaly, store, settings, client=client)

        assert result.alternatives_considered == ["always-slow -- ruled out by delta"]
        assert result.used_fallback is False

    def test_a_correct_diagnosis_is_never_lost_to_a_missing_field(
        self, anomaly: Anomaly, store: Store, settings: Settings
    ) -> None:
        """If it comes back empty a second time we ACCEPT it. A thin answer beats
        discarding a correct fault class over a presentational field."""
        client = ScriptedClient(
            [
                Response([tool_use("get_worker_baseline", rank=0)]),
                Response([tool_use("compare_workers")]),
                Response([submit(alternatives_considered=[])]),
                Response([submit(alternatives_considered=[])]),
            ]
        )
        result = diagnose(anomaly, store, settings, client=client)

        assert result.used_fallback is False
        assert result.fault_class.value == "silent_straggler"
        assert result.alternatives_considered == []

    def test_schema_requires_a_non_empty_array(self) -> None:
        from copilot.agent.prompts import SUBMIT_DIAGNOSIS_TOOL

        field = SUBMIT_DIAGNOSIS_TOOL["input_schema"]["properties"]["alternatives_considered"]

        assert field["minItems"] == 1
        assert "alternatives_considered" in SUBMIT_DIAGNOSIS_TOOL["input_schema"]["required"]


class TestEvidenceRendersRealNumbers:
    """The evidence chain is a DEMO ASSET -- it goes on a slide.

    MEASURED: after `get_worker_baseline` was rewritten to run the real detector,
    its return keys changed but `_summarise` still asked for the old ones, so the
    hero case rendered "now None%, delta Nonepp" on the reasoning slide. The
    diagnosis itself was correct; the sentence describing it was not. Nothing
    caught it because no test read the rendered string.
    """

    def test_summary_keys_exist_in_the_tool_output(self, store: Store) -> None:
        """Pins the renderer to the tool. Either both change or neither does."""
        from copilot.agent.diagnose import _summarise

        registry = ToolRegistry(store, "job_1", Settings())
        data = registry.execute("get_worker_baseline", {"rank": 0})["data"]

        assert "None" not in _summarise("get_worker_baseline", data)

    def test_every_tool_summarises_without_none(self, store: Store) -> None:
        """Same guard across the whole Substrate A tool surface."""
        from copilot.agent.diagnose import _summarise

        registry = ToolRegistry(store, "job_1", Settings())
        for name, args in (
            ("get_worker_baseline", {"rank": 0}),
            ("compare_workers", {}),
            ("get_worker_timeline", {"rank": 0}),
        ):
            result = registry.execute(name, args)
            assert result["ok"], f"{name} failed: {result.get('error')}"
            summary = _summarise(name, result["data"])
            assert "None" not in summary, f"{name} rendered a None: {summary}"


def test_substrate_b_tool_results_carry_provenance(anomaly: Anomaly) -> None:
    """Layer 1 of 4 for R-05, asserted on the envelope the model actually sees."""
    from copilot.agent.tools import _ok

    envelope = _ok("B", {"machine": "m-1"})

    assert envelope["provenance"] == TIER_B_PROVENANCE
    assert "no join key" in envelope["caveat"].lower()
