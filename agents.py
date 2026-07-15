"""
agents.py
---------
Core agent abstraction. Each Agent has:
  - a narrow system_prompt (its "job description")
  - a set of tools it's allowed to call
  - a run() method implementing the classic agentic LOOP:
        think -> decide to call a tool (or not) -> observe result -> repeat
        -> produce a final answer or a handoff decision

This file supports two backends, switched by one flag:
  - MOCK backend: deterministic, rule-based "reasoning" so the whole project
    runs instantly with no API key. Good for demos, tests, and interviews
    where you want to explain the control flow without burning API credits.
  - REAL backend: actual calls to the Claude API with real tool use, so you
    can flip a switch and see genuine LLM-driven agent behavior.

This split is itself a talking point for interviews: it shows you understand
that "agentic" is a control-flow pattern, not something that only exists
when a real LLM is plugged in.
"""

from dataclasses import dataclass, field
from typing import Callable, Optional
import os

from tools import TOOL_IMPLEMENTATIONS, ANTHROPIC_TOOL_SCHEMAS

USE_REAL_API = bool(os.environ.get("ANTHROPIC_API_KEY"))


@dataclass
class AgentResponse:
    content: str
    handoff_to: Optional[str] = None       # name of another agent to route to
    tool_trace: list = field(default_factory=list)  # (tool_name, args, result)
    needs_human: bool = False


class Agent:
    def __init__(self, name: str, system_prompt: str, tool_names: list[str],
                 mock_policy: Callable[[str, dict], "AgentResponse"]):
        """
        mock_policy: a function (user_message, context) -> AgentResponse that
        implements this agent's decision logic in mock mode. In real mode,
        the same decision is instead made by the LLM via tool-calling.
        """
        self.name = name
        self.system_prompt = system_prompt
        self.tool_names = tool_names
        self.mock_policy = mock_policy

    def _call_tool(self, tool_name: str, **kwargs):
        assert tool_name in self.tool_names, f"{self.name} has no access to tool '{tool_name}'"
        return TOOL_IMPLEMENTATIONS[tool_name](**kwargs)

    def run(self, user_message: str, context: dict) -> AgentResponse:
        if USE_REAL_API:
            return self._run_real(user_message, context)
        return self._run_mock(user_message, context)

    def _run_mock(self, user_message: str, context: dict) -> AgentResponse:
        # Delegate to this agent's hand-written policy. Tool calls made
        # inside mock_policy go through self._call_tool so the trace is
        # captured identically to the real-API path.
        return self.mock_policy(self, user_message, context)

    def _run_real(self, user_message: str, context: dict):
        """
        Real Claude API agentic loop with tool use. Requires:
            pip install anthropic
        and ANTHROPIC_API_KEY set in the environment.
        """
        import anthropic

        client = anthropic.Anthropic()
        tools = [ANTHROPIC_TOOL_SCHEMAS[t] for t in self.tool_names]
        messages = [{"role": "user", "content": user_message}]
        tool_trace = []

        for _ in range(5):  # cap the agentic loop to avoid runaway calls
            resp = client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=1024,
                system=self.system_prompt,
                tools=tools,
                messages=messages,
            )

            if resp.stop_reason != "tool_use":
                final_text = "".join(b.text for b in resp.content if b.type == "text")
                return AgentResponse(content=final_text, tool_trace=tool_trace)

            messages.append({"role": "assistant", "content": resp.content})
            tool_results = []
            for block in resp.content:
                if block.type == "tool_use":
                    result = self._call_tool(block.name, **block.input)
                    tool_trace.append((block.name, block.input, result))
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": str(result),
                    })
            messages.append({"role": "user", "content": tool_results})

        return AgentResponse(content="[max tool-call loop reached]", tool_trace=tool_trace)
