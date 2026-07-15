# Multi-agent customer support system

A minimal, fully-working reference implementation of agentic AI orchestration —
built to demonstrate the core patterns used in production multi-agent
systems, not to be a toy chatbot.

Runs with **zero API key** in mock mode (deterministic rule-based agent
decisions) so you can read the code and see the exact control flow. Flip one
environment variable and every agent switches to real Claude API calls with
genuine tool use — no other code changes required.

## Quickstart

```bash
python main.py
```

To run with the real Claude API instead of mock mode:

```bash
pip install anthropic
export ANTHROPIC_API_KEY=sk-...
python main.py
```

## Architecture

```
User request
     |
     v
Orchestrator / Triage agent   <- classifies the request, no tools of its own
     |
     +---> Billing agent     (tools: get_account_info, check_payment_status)
     +---> Technical agent   (tools: check_system_status, run_diagnostics)
     +---> Refund agent      (tools: process_refund)
     |
     v
Shared context ("blackboard")  <- account_id, conversation history, carried across handoffs
     |
     v
Evaluator agent                <- quality gate before any reply is sent
```

## Patterns demonstrated (and why each exists)

- **Orchestrator-worker**: `triage_agent` never tries to solve the problem —
  it only classifies and routes. This keeps each agent's system prompt
  narrow, which in practice makes an LLM agent dramatically more reliable
  than one giant prompt trying to do everything.
- **Sequential handoff with shared context**: `SharedContext` in
  `orchestrator.py` is the "blackboard" — state that persists across agent
  handoffs (account ID, conversation history) so the technical agent doesn't
  have to re-ask who the customer is.
- **Tool use**: every specialist agent has a *restricted* tool list
  (`tool_names`). The billing agent physically cannot call `process_refund`
  — this is a real safety boundary, not just a convention, enforced in
  `Agent._call_tool`.
- **Evaluator-optimizer (quality gate)**: `evaluator_agent` reviews every
  draft reply before it's returned. In a full production version, a FAIL
  would loop back to the specialist with feedback instead of just flagging
  for a human — that's the natural next extension (see below).
- **Guardrails / escalation**: `refund_agent` hard-codes a policy (refunds
  over $100 require human approval) at the tool level, not just the prompt
  level — so even if the model "decides" to approve a large refund, the
  tool itself refuses. This is the single most important lesson from real
  agent deployments: **never rely on the prompt alone for safety-critical
  rules.**
- **Parallel fan-out**: `run_parallel_demo()` in `main.py` shows the
  `asyncio.gather` pattern for independent tool calls (system status +
  account diagnostics), which is how you'd actually implement this for
  latency in production instead of calling tools one at a time.
- **Mock/real backend split**: `USE_REAL_API` in `agents.py` swaps between a
  rule-based mock policy and genuine Claude tool-calling with the same
  `Agent` interface. This is a useful pattern in real teams too — it lets
  you build and test orchestration logic without burning API spend.

## Project structure

```
tools.py               Mock backend + tool schemas (Anthropic tool-use format)
agents.py               Agent base class, mock/real dual backend, agentic loop
specialist_agents.py     The actual agents: triage, billing, technical, refund, evaluator
orchestrator.py          Routing, handoff, shared context, evaluator gate
main.py                  Runnable demo scenarios + async parallel example
```

## Extending this project (good next steps for your portfolio)

- Add a real vector DB-backed knowledge agent (RAG) as another specialist.
- Make the evaluator failure loop back to the specialist with feedback
  instead of escalating immediately (true evaluator-optimizer loop).
- Add a `memory.py` that persists `SharedContext` across sessions.
- Wrap `Orchestrator.handle` in a FastAPI endpoint and deploy it — turns
  this from a script into a demo-able live system, which is worth far more
  in an interview than a repo someone has to run locally.
- Add tracing/observability (e.g. log every `TraceStep` to a file or a tool
  like LangSmith/Helicone) — production agent systems live or die on
  observability, and mentioning this shows maturity.

## Talking about this in interviews

If asked "tell me about a project," this project lets you speak concretely
to things interviewers actually probe for:

- *"How do you keep an agent's tool access safe?"* → restricted `tool_names`
  per agent, policy enforced at the tool layer not just the prompt.
- *"How do you handle an agent giving a bad answer?"* → evaluator-optimizer
  gate, with a designed (if not fully implemented) retry loop.
- *"Why split into multiple agents instead of one big prompt?"* → narrower
  system prompts are more reliable; tool access can be scoped per role;
  agents can be developed, tested, and evaluated independently.
- *"How would you make this faster/cheaper at scale?"* → parallel fan-out
  for independent tool calls, and routing simple queries to a cheaper/smaller
  model while reserving a larger model for the orchestrator's classification
  step or complex specialist reasoning.
