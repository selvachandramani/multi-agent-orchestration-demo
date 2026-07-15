"""
orchestrator.py
----------------
The coordinator. This is the piece that turns a handful of independent
agents into a *system*. Responsibilities:

  1. Route the incoming request to the right first agent (triage).
  2. Follow handoffs between agents, carrying shared context forward
     (the "blackboard" -- see SharedContext below).
  3. Run every draft reply through an evaluator agent before it goes out
     (evaluator-optimizer pattern) -- retry once if it fails.
  4. Produce a full execution trace, because in production you need to be
     able to answer "why did the system do that" -- this is also exactly
     what interviewers ask about.
"""

from dataclasses import dataclass, field
from specialist_agents import triage_agent, billing_agent, technical_agent, refund_agent, evaluator_agent


@dataclass
class SharedContext:
    """The 'blackboard': state every agent can read and write to."""
    account_id: str
    conversation_history: list = field(default_factory=list)
    refund_amount: float = 49.00

    def __getitem__(self, key):
        return getattr(self, key)

    def get(self, key, default=None):
        return getattr(self, key, default)


@dataclass
class TraceStep:
    agent: str
    input_summary: str
    output: str
    tool_calls: list


class Orchestrator:
    def __init__(self):
        self.agents = {
            "triage": triage_agent,
            "billing": billing_agent,
            "technical": technical_agent,
            "refund": refund_agent,
        }
        self.evaluator = evaluator_agent

    def handle(self, user_message: str, context: SharedContext, max_hops: int = 4) -> dict:
        trace: list[TraceStep] = []
        current_agent_name = "triage"
        message = user_message
        hops = 0

        while hops < max_hops:
            hops += 1
            agent = self.agents[current_agent_name]
            response = agent.run(message, vars(context))

            trace.append(TraceStep(
                agent=agent.name,
                input_summary=message[:80],
                output=response.content,
                tool_calls=[t[0] for t in response.tool_trace],
            ))

            if response.handoff_to:
                current_agent_name = response.handoff_to
                message = user_message  # specialist gets the original request
                continue

            # No further handoff -- this is a draft final answer.
            draft = response.content
            eval_result = self.evaluator.run(draft, vars(context))
            trace.append(TraceStep(
                agent="evaluator",
                input_summary=draft[:80],
                output=eval_result.content,
                tool_calls=[],
            ))

            if eval_result.content.startswith("PASS"):
                return {
                    "final_answer": draft,
                    "needs_human": response.needs_human,
                    "trace": trace,
                }
            else:
                # In a real system you'd re-prompt the specialist with the
                # evaluator's feedback and let it try again. Here we just
                # surface the failure since our mock policies are deterministic.
                return {
                    "final_answer": draft,
                    "needs_human": True,
                    "eval_failure": eval_result.content,
                    "trace": trace,
                }

        return {
            "final_answer": "Sorry, I wasn't able to resolve this -- routing you to a human agent.",
            "needs_human": True,
            "trace": trace,
        }
