"""
specialist_agents.py
---------------------
Defines the actual agents in our support system and, for mock mode, the
rule-based policy that stands in for "what the LLM would decide." Swap
USE_REAL_API on and these same Agent objects call the real Claude API
instead -- the orchestrator doesn't need to know or care which mode it's in.
"""

from agents import Agent, AgentResponse

# ---------------------------------------------------------------------------
# Triage / orchestrator-facing router agent
# ---------------------------------------------------------------------------

def _triage_policy(agent: Agent, user_message: str, context: dict) -> AgentResponse:
    text = user_message.lower()
    if any(w in text for w in ["charge", "invoice", "payment", "billed", "bill"]):
        return AgentResponse(content="Routing to billing.", handoff_to="billing")
    if any(w in text for w in ["refund", "money back", "cancel my subscription"]):
        return AgentResponse(content="Routing to refunds.", handoff_to="refund")
    if any(w in text for w in ["error", "bug", "not working", "down", "slow", "crash"]):
        return AgentResponse(content="Routing to technical.", handoff_to="technical")
    return AgentResponse(content="I can help with billing, refunds, or technical issues. Could you say more?")


triage_agent = Agent(
    name="triage",
    system_prompt=(
        "You are a triage agent for a SaaS support system. Read the customer's "
        "message and decide which specialist should handle it: billing, refund, "
        "or technical. Do not attempt to solve the issue yourself -- just route it."
    ),
    tool_names=[],
    mock_policy=_triage_policy,
)


# ---------------------------------------------------------------------------
# Billing agent
# ---------------------------------------------------------------------------

def _billing_policy(agent: Agent, user_message: str, context: dict) -> AgentResponse:
    account_id = context["account_id"]
    trace = []

    info = agent._call_tool("get_account_info", account_id=account_id)
    trace.append(("get_account_info", {"account_id": account_id}, info))

    payment = agent._call_tool("check_payment_status", account_id=account_id)
    trace.append(("check_payment_status", {"account_id": account_id}, payment))

    if payment.get("status") == "failed":
        content = (
            f"I checked your account ({info['name']}, {info['plan']} plan). Your last "
            f"payment failed and you have ${payment['balance_due']:.2f} outstanding. "
            "I'd recommend updating your card on file -- would you like me to send you "
            "the billing portal link?"
        )
    else:
        content = f"Your account is in good standing, {info['name']} -- no outstanding balance."

    return AgentResponse(content=content, tool_trace=trace)


billing_agent = Agent(
    name="billing",
    system_prompt=(
        "You are a billing support specialist. Use your tools to look up the "
        "customer's account and payment status before answering. Be concise and "
        "concrete about numbers."
    ),
    tool_names=["get_account_info", "check_payment_status"],
    mock_policy=_billing_policy,
)


# ---------------------------------------------------------------------------
# Technical agent -- demonstrates a PARALLEL tool-call pattern
# ---------------------------------------------------------------------------

def _technical_policy(agent: Agent, user_message: str, context: dict) -> AgentResponse:
    account_id = context["account_id"]
    trace = []

    # In a real async system these two calls would run concurrently with
    # asyncio.gather() since they're independent -- see main.py for the
    # async demo of this exact pattern.
    status = agent._call_tool("check_system_status", component="dashboard")
    trace.append(("check_system_status", {"component": "dashboard"}, status))

    diag = agent._call_tool("run_diagnostics", account_id=account_id)
    trace.append(("run_diagnostics", {"account_id": account_id}, diag))

    parts = []
    if status["status"] != "operational":
        parts.append(f"our {status['component']} is currently experiencing '{status['status']}' -- that's likely part of it")
    if diag.get("recent_errors"):
        parts.append(f"I also see a recent error on your account: {diag['recent_errors'][0]}")
    if not parts:
        parts.append("I don't see any active incidents on our side or errors on your account")

    content = "I checked our system status and your account diagnostics: " + "; ".join(parts) + "."
    return AgentResponse(content=content, tool_trace=trace)


technical_agent = Agent(
    name="technical",
    system_prompt=(
        "You are a technical support specialist. Check system status and run "
        "diagnostics on the customer's account before responding."
    ),
    tool_names=["check_system_status", "run_diagnostics"],
    mock_policy=_technical_policy,
)


# ---------------------------------------------------------------------------
# Refund agent -- demonstrates a policy guardrail that can escalate to human
# ---------------------------------------------------------------------------

def _refund_policy(agent: Agent, user_message: str, context: dict) -> AgentResponse:
    account_id = context["account_id"]
    amount = context.get("refund_amount", 49.00)
    trace = []

    result = agent._call_tool(
        "process_refund", account_id=account_id, amount=amount, reason=user_message
    )
    trace.append(("process_refund", {"account_id": account_id, "amount": amount}, result))

    if result.get("status") == "escalation_required":
        return AgentResponse(
            content=f"This refund (${amount:.2f}) exceeds what I can approve automatically -- I'm escalating it to a human agent for review.",
            tool_trace=trace,
            needs_human=True,
        )

    return AgentResponse(
        content=f"Done -- I've processed a ${amount:.2f} refund (ref {result['refund_id']}). It should appear in 3-5 business days.",
        tool_trace=trace,
    )


refund_agent = Agent(
    name="refund",
    system_prompt=(
        "You are a refunds specialist. Process refunds using your tool. Refunds "
        "over $100 must be escalated to a human -- never override that."
    ),
    tool_names=["process_refund"],
    mock_policy=_refund_policy,
)


# ---------------------------------------------------------------------------
# Evaluator agent -- the "evaluator-optimizer" quality gate pattern
# ---------------------------------------------------------------------------

def _evaluator_policy(agent: Agent, user_message: str, context: dict) -> AgentResponse:
    # user_message here is actually the draft reply from the specialist.
    draft = user_message
    issues = []
    if len(draft) > 600:
        issues.append("response is too long")
    if "$" in draft and not any(c.isdigit() for c in draft):
        issues.append("mentions money without a concrete figure")
    if not draft.strip():
        issues.append("empty response")

    if issues:
        return AgentResponse(content=f"FAIL: {', '.join(issues)}")
    return AgentResponse(content="PASS")


evaluator_agent = Agent(
    name="evaluator",
    system_prompt=(
        "You are a quality-control agent. Review a draft support reply for "
        "correctness, tone, and completeness before it's sent to the customer. "
        "Respond PASS or FAIL with reasons."
    ),
    tool_names=[],
    mock_policy=_evaluator_policy,
)
