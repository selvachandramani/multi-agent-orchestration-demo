"""
main.py
-------
Run this to see the whole system work end-to-end:

    python main.py

No API key needed -- runs in mock mode by default. Set ANTHROPIC_API_KEY
in your environment (and `pip install anthropic`) to switch every agent
to real Claude API calls with zero other code changes.
"""

import asyncio
import time

from orchestrator import Orchestrator, SharedContext
from agents import USE_REAL_API
from tools import check_system_status, run_diagnostics


def print_trace(result: dict):
    print("-" * 70)
    for step in result["trace"]:
        tools = f" [tools: {', '.join(step.tool_calls)}]" if step.tool_calls else ""
        print(f"  [{step.agent:>10}] {step.output}{tools}")
    print("-" * 70)
    print(f"  FINAL ANSWER: {result['final_answer']}")
    if result.get("needs_human"):
        print("  -> flagged for human follow-up")
    print()


def run_scenarios():
    orch = Orchestrator()

    scenarios = [
        ("acct_1001", "Why was I charged again? My payment seems to have failed."),
        ("acct_1002", "The dashboard has been really slow today, is something down?"),
        ("acct_1001", "I want a refund, this isn't what I signed up for."),
    ]

    for account_id, message in scenarios:
        print(f"\n=== Customer ({account_id}): \"{message}\"")
        context = SharedContext(account_id=account_id)
        result = orch.handle(message, context)
        print_trace(result)


# ---------------------------------------------------------------------------
# Bonus: PARALLEL fan-out pattern using asyncio.
# The technical agent's two lookups (system status + account diagnostics)
# are independent, so a production version would run them concurrently
# instead of sequentially. This shows that pattern explicitly.
# ---------------------------------------------------------------------------

async def run_parallel_demo():
    print("\n=== Parallel tool-call demo (asyncio.gather) ===")

    async def async_status():
        return await asyncio.to_thread(check_system_status, "dashboard")

    async def async_diag():
        return await asyncio.to_thread(run_diagnostics, "acct_1001")

    start = time.time()
    status, diag = await asyncio.gather(async_status(), async_diag())
    elapsed = time.time() - start

    print(f"  status={status}")
    print(f"  diagnostics={diag}")
    print(f"  both calls completed concurrently in {elapsed:.3f}s "
          f"(would be ~2x slower run sequentially)")


if __name__ == "__main__":
    print(f"Running in {'REAL Claude API' if USE_REAL_API else 'MOCK'} mode\n")
    run_scenarios()
    asyncio.run(run_parallel_demo())
