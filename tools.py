"""
tools.py
--------
Mock "backend systems" that agents call as tools. In a real deployment these
would hit a billing API, a ticketing system, a monitoring dashboard, etc.
Keeping them as simple Python functions with a fake in-memory DB lets the
whole project run with zero external dependencies and zero API key, so
anyone cloning the repo can see it work in 10 seconds.

Each tool is described twice:
  1. As a JSON schema (ANTHROPIC_TOOL_SCHEMAS) -> this is what you'd hand to
     the real Claude API's `tools` parameter for real tool-calling.
  2. As a Python function (TOOL_IMPLEMENTATIONS) -> what actually executes
     when an agent decides to call that tool, in mock or real mode alike.
"""

import random
import time

# ---------------------------------------------------------------------------
# Fake backend data
# ---------------------------------------------------------------------------

_FAKE_ACCOUNTS = {
    "acct_1001": {
        "name": "Priya Nair",
        "plan": "Pro",
        "balance_due": 49.00,
        "last_payment_status": "failed",
        "open_tickets": 1,
    },
    "acct_1002": {
        "name": "Diego Alvarez",
        "plan": "Team",
        "balance_due": 0.00,
        "last_payment_status": "succeeded",
        "open_tickets": 0,
    },
}

_FAKE_SYSTEM_STATUS = {
    "api": "operational",
    "dashboard": "degraded_performance",
    "webhooks": "operational",
}


# ---------------------------------------------------------------------------
# Tool implementations
# ---------------------------------------------------------------------------

def get_account_info(account_id: str) -> dict:
    time.sleep(0.05)  # simulate network latency
    return _FAKE_ACCOUNTS.get(account_id, {"error": "account not found"})


def check_payment_status(account_id: str) -> dict:
    time.sleep(0.05)
    acct = _FAKE_ACCOUNTS.get(account_id)
    if not acct:
        return {"error": "account not found"}
    return {
        "account_id": account_id,
        "status": acct["last_payment_status"],
        "balance_due": acct["balance_due"],
    }


def process_refund(account_id: str, amount: float, reason: str) -> dict:
    time.sleep(0.05)
    acct = _FAKE_ACCOUNTS.get(account_id)
    if not acct:
        return {"error": "account not found"}
    # simple policy guardrail a real refund agent would enforce
    if amount > 100:
        return {
            "status": "escalation_required",
            "reason": "refunds over $100 require human approval",
        }
    return {
        "status": "approved",
        "account_id": account_id,
        "amount": amount,
        "reason": reason,
        "refund_id": f"rf_{random.randint(1000, 9999)}",
    }


def check_system_status(component: str) -> dict:
    time.sleep(0.05)
    return {
        "component": component,
        "status": _FAKE_SYSTEM_STATUS.get(component, "unknown_component"),
    }


def run_diagnostics(account_id: str) -> dict:
    time.sleep(0.05)
    acct = _FAKE_ACCOUNTS.get(account_id)
    if not acct:
        return {"error": "account not found"}
    return {
        "account_id": account_id,
        "open_tickets": acct["open_tickets"],
        "recent_errors": ["429 rate limit at 09:14"] if acct["open_tickets"] else [],
    }


TOOL_IMPLEMENTATIONS = {
    "get_account_info": get_account_info,
    "check_payment_status": check_payment_status,
    "process_refund": process_refund,
    "check_system_status": check_system_status,
    "run_diagnostics": run_diagnostics,
}


# ---------------------------------------------------------------------------
# Tool schemas, in the format the real Anthropic API expects
# ---------------------------------------------------------------------------

ANTHROPIC_TOOL_SCHEMAS = {
    "get_account_info": {
        "name": "get_account_info",
        "description": "Look up a customer's account: plan, balance due, payment status.",
        "input_schema": {
            "type": "object",
            "properties": {"account_id": {"type": "string"}},
            "required": ["account_id"],
        },
    },
    "check_payment_status": {
        "name": "check_payment_status",
        "description": "Check whether a customer's last payment succeeded or failed.",
        "input_schema": {
            "type": "object",
            "properties": {"account_id": {"type": "string"}},
            "required": ["account_id"],
        },
    },
    "process_refund": {
        "name": "process_refund",
        "description": "Issue a refund for a customer. Refunds over $100 are auto-escalated to a human.",
        "input_schema": {
            "type": "object",
            "properties": {
                "account_id": {"type": "string"},
                "amount": {"type": "number"},
                "reason": {"type": "string"},
            },
            "required": ["account_id", "amount", "reason"],
        },
    },
    "check_system_status": {
        "name": "check_system_status",
        "description": "Check operational status of a system component (api, dashboard, webhooks).",
        "input_schema": {
            "type": "object",
            "properties": {"component": {"type": "string"}},
            "required": ["component"],
        },
    },
    "run_diagnostics": {
        "name": "run_diagnostics",
        "description": "Run technical diagnostics on a customer's account for open tickets and recent errors.",
        "input_schema": {
            "type": "object",
            "properties": {"account_id": {"type": "string"}},
            "required": ["account_id"],
        },
    },
}
