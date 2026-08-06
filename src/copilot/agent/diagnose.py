"""The diagnosis agent -- a bounded LLM tool-use loop.

This is where the LLM earns its place: correlating heterogeneous signals into a causal
story is genuinely what language models are good at, and genuinely what statistics is
bad at. Detection is not.

It is a real agent loop. Given an Anomaly, the model must gather evidence before
concluding: hypothesis -> tool call -> evaluate -> refine or conclude. Bounded by
`agent_max_tool_calls`.

Every tool call and result is recorded into Diagnosis.evidence. That chain is rendered
live in the console and is the single clearest proof to a judge that this is not a
wrapper. Treat it as a demo asset.

TODO T-20: implement.
"""

from __future__ import annotations

from copilot.models import Anomaly, Diagnosis
from copilot.store import Store


class DiagnosisAgent:
    def __init__(self, store: Store) -> None:
        self.store = store

    def diagnose(self, anomaly: Anomaly) -> Diagnosis:
        """Anomaly in, Diagnosis out.

        Loop:
          1. Build the system prompt (agent/prompts.py) + the anomaly as user turn.
          2. Call the model with TOOL_SCHEMAS.
          3. While the response contains tool_use blocks and calls < max:
               - execute via ToolExecutor
               - append an Evidence entry (tool, args, what it found, whether it
                 supported or contradicted the working hypothesis)
               - feed the result back
          4. Parse the final structured conclusion into a Diagnosis.

        Requirements:
          - MUST make at least 2 tool calls before concluding. If the model tries to
            conclude immediately, push back once with a follow-up turn. A diagnosis
            with an empty evidence chain has no demo value.
          - Confidence must be calibrated. Instruct explicitly, and never post-process
            it upward.
          - Populate `alternatives_considered` -- ruled-out hypotheses are more
            persuasive to a judge than the conclusion itself.
          - On ANY exception, or when settings.use_llm is False, fall through to
            fallback.diagnose() and set used_fallback=True. The demo must never
            hard-fail on a network hiccup.
        """
        raise NotImplementedError("T-20")
