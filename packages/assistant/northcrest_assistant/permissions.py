"""What an agent may do, by level. This sits between an agent's tool request and anything that changes data.

Level 1  read only.
Level 2  organize inside the app (notes, tasks, drafts, CRM records).
Level 3  an external or committing step. The owner's own request, or a confirm card, is the approval.
Level 4  needs the owner's explicit decision (prices, discounts, refunds, contracts, deleting records). An agent never runs it.
"""

import hashlib
import json
from dataclasses import dataclass

READ_ONLY_LEVEL = 1


@dataclass(frozen=True)
class Policy:
    level: int
    approval: str  # not_required, owner_request or card


# Every save tool in chat, and what approves it. A tool that is not listed here is refused.
POLICIES: dict[str, Policy] = {
    "create_lead": Policy(2, "owner_request"),
    "add_contact": Policy(2, "owner_request"),
    "add_company": Policy(2, "owner_request"),
    "create_task": Policy(2, "owner_request"),
    "add_goal": Policy(2, "owner_request"),
    "add_vendor": Policy(2, "owner_request"),
    "create_quote": Policy(2, "owner_request"),
    "create_invoice": Policy(2, "owner_request"),
    "schedule_meeting": Policy(3, "owner_request"),
    "email_me": Policy(3, "owner_request"),
    "set_revenue_goal": Policy(2, "owner_request"),
}

# How each chat action is approved. The owner asked for it in chat, so that request is the approval and it runs at once.
CARD_POLICIES: dict[str, Policy] = {
    "add_contact": Policy(2, "owner_request"),
    "create_task": Policy(2, "owner_request"),
    "create_meeting": Policy(3, "owner_request"),
    "send_email": Policy(3, "owner_request"),
}

# The only things that still wait on a second tap: sending an invoice and making a payment.
CONFIRM_FIRST = frozenset({"send_invoice", "make_payment"})

# What agents can never do on their own, however they are asked.
OWNER_ONLY = frozenset({"owner"})
LEVEL_FOUR = frozenset({"change_price", "offer_discount", "issue_refund", "sign_contract", "delete_record"})


def policy_for(tool: str) -> Policy | None:
    return POLICIES.get(tool)


def refusal(tool: str, role: str) -> str:
    """Empty when the tool may run now. Otherwise a plain reason, which is logged and sent back to the model."""
    if tool in LEVEL_FOUR:
        return "That needs the owner's own decision. Agents never do it."
    policy = POLICIES.get(tool)
    if policy is None:
        return "That tool is not allowed."
    if role not in OWNER_ONLY:
        return "Only the owner can have this saved from chat."
    if policy.level >= 4:
        return "That needs the owner's own decision."
    return ""


def idempotency_key(tool: str, arguments: dict) -> str:
    """The same save asked twice (a retry, a double send) has the same key, so it can be recognised and run once."""
    return hashlib.sha256(json.dumps({"tool": tool, "args": arguments}, sort_keys=True, default=str).encode()).hexdigest()
