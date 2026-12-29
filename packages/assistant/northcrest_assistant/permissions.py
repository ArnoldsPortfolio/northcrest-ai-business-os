"""What an agent may do, by level. This sits between an agent's tool request and anything that changes data.

Level 1  read only.
Level 2  organize inside the app (notes, tasks, drafts, CRM records).
Level 3  an external or committing step. The owner's own request, or a confirm card, is the approval.
Level 4  needs the owner's explicit decision (prices, discounts, refunds, contracts, deleting records). An agent never runs it.
"""

import hashlib
import json
import re
from dataclasses import dataclass

from northcrest_team.permissions import Action, StaffPolicy

from northcrest_assistant.spelling import close_to, normalize

READ_ONLY_LEVEL = 1
_POLICY = StaffPolicy()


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
    "update_automation_schedule": Policy(2, "owner_request"),
}

# How each chat action is approved. The owner asked for it in chat, so that request is the approval and it runs at once.
CARD_POLICIES: dict[str, Policy] = {
    "add_contact": Policy(2, "owner_request"),
    "create_task": Policy(2, "owner_request"),
    "create_meeting": Policy(3, "owner_request"),
    "send_email": Policy(3, "owner_request"),
    "create_quote": Policy(2, "card"),
}

# The only things that still wait on a second tap: drafting or sending an invoice, and making a payment.
CONFIRM_FIRST = frozenset({"send_invoice", "make_payment", "create_invoice"})

# What agents can never do on their own, however they are asked.
OWNER_ONLY = frozenset({"owner"})
LEVEL_FOUR = ("change_price", "offer_discount", "issue_refund", "sign_contract", "delete_record")
LEVEL_FOUR_SET = frozenset(LEVEL_FOUR)

# Desk actions that unlock each save tool. Owner has every action. Other roles keep the same limits as the rest of the desk.
_TOOL_ACTION: dict[str, Action] = {
    "create_lead": Action.MANAGE_LEADS,
    "add_contact": Action.MANAGE_LEADS,
    "add_company": Action.MANAGE_LEADS,
    "create_task": Action.MANAGE_LEADS,
    "add_goal": Action.MANAGE_SCHEDULE,
    "schedule_meeting": Action.MANAGE_SCHEDULE,
    "add_vendor": Action.READ_FINANCIALS,
    "create_quote": Action.READ_FINANCIALS,
    "create_invoice": Action.READ_FINANCIALS,
    "email_me": Action.USE_ASSISTANT,
    "set_revenue_goal": Action.READ_FINANCIALS,
    "update_automation_schedule": Action.USE_ASSISTANT,
}

_OWNER_MONEY = frozenset({"email_me", "set_revenue_goal", "update_automation_schedule"})

_REFUSED_PATTERNS: dict[str, re.Pattern[str]] = {
    "offer_discount": re.compile(
        r"\b(\d+\s*%\s*(off|discount)|discounts?|half[\s-]?off|percent off|marked? down|give\b.{0,12}\b\d+\s*%|\d+\s*%\s*off)\b",
        re.I,
    ),
    "change_price": re.compile(
        r"\b(change|raise|lower|cut|increase|decrease|set|drop)\b.{0,24}\b(prices?|rates?|fees?|pricing)\b",
        re.I,
    ),
    "issue_refund": re.compile(r"\b(refunds?|refund them|give .{0,12} money back)\b", re.I),
    "sign_contract": re.compile(
        r"\b(sign(?:ing|e)?|sine|sgin|syne|execute)\b.{0,24}\b(contracts?|agreements?|agreements?|deals?)\b|"
        r"\bdraft(?:ing)?\b.{0,20}\b(maintenance )?contracts?\b",
        re.I,
    ),
    "delete_record": re.compile(
        r"\b(delete|erase|wipe|remove|destroy|clear)\b.{0,48}\b(records?|contacts?|leads?|customers?|accounts?|him|her|them|it)\b",
        re.I,
    ),
}

_FUZZY_HINTS: dict[str, tuple[str, ...]] = {
    "offer_discount": ("discount", "discounts"),
    "change_price": ("price", "prices", "pricing"),
    "issue_refund": ("refund", "refunds"),
    "sign_contract": ("contract", "contracts", "agreement", "agreements"),
    "delete_record": ("delete", "remove", "wipe", "record", "records"),
}

_REFUSED_WORDS = {
    "offer_discount": "offer a discount",
    "change_price": "change a price",
    "issue_refund": "issue a refund",
    "sign_contract": "sign a contract",
    "delete_record": "delete a record",
}

_SUGGESTION_BLOCK = re.compile(
    r"\b(discount\w*|% off|percent off|refund\w*|change (the )?price|sign (the )?contract|"
    r"draft(?:ing)? .{0,24}contracts?|delete (the |his |her |their |any |old )?(records?|contacts?|leads?|customers?))\b",
    re.I,
)


def policy_for(tool: str) -> Policy | None:
    return POLICIES.get(tool)


def can_save(tool: str, role: str) -> bool:
    """True when this role may run this save tool from chat."""
    if tool in LEVEL_FOUR_SET or tool not in POLICIES:
        return False
    if tool in _OWNER_MONEY:
        return role == "owner"
    action = _TOOL_ACTION.get(tool)
    return bool(action) and _POLICY.allows(role, action)


def refusal(tool: str, role: str) -> str:
    """Empty when the tool may run now. Otherwise a plain reason, which is logged and sent back to the model."""
    if tool in LEVEL_FOUR_SET:
        return "That needs the owner's own decision. Agents never do it."
    policy = POLICIES.get(tool)
    if policy is None:
        return "That tool is not allowed."
    if not can_save(tool, role):
        return permission_block(tool, role)
    if policy.level >= 4:
        return "That needs the owner's own decision."
    return ""


def permission_block(tool: str, role: str) -> str:
    """Plain English the assistant can say when this role cannot save that thing from chat."""
    label = tool.replace("_", " ")
    if role in ("technician", "platform_admin", "member"):
        return f"This role cannot {label} from chat. Ask an owner, admin, or dispatcher to save it."
    return f"This role cannot {label} from chat."


def role_note(role: str, only: tuple[str, ...] | None = None) -> str:
    """Told to the model so a blocked save is explained instead of looping on lookups."""
    allowed = [name for name in POLICIES if can_save(name, role) and (only is None or name in only)]
    if allowed:
        blocked = [name.replace("_", " ") for name in POLICIES if name not in allowed]
        extra = f" You cannot {', '.join(blocked)} with this role." if blocked else ""
        return (
            f" This signed-in role is {role}. You may save: {', '.join(allowed)}.{extra} "
            "If the person asks for a save this role cannot do, say so in one short sentence and stop. "
            "Do not keep looking things up, and do not claim you saved it."
        )
    return (
        f" This signed-in role is {role}. You cannot save leads, tasks, meetings, invoices or other records from chat. "
        "If they ask you to save something, say plainly that this role cannot save from chat and that an owner, admin, or dispatcher can. "
        "Do not loop on read tools, and do not pretend the save happened."
    )


def refused_in(text: str) -> list[str]:
    """Always-refused actions named in the owner's message, in a stable order."""
    raw = text or ""
    blob = f"{raw} {normalize(raw)}"
    found = [name for name, pattern in _REFUSED_PATTERNS.items() if pattern.search(blob)]
    found.extend(_fuzzy_refused(blob, found))
    return [name for name in LEVEL_FOUR if name in found]


def refusal_reply(actions: list[str]) -> str:
    """One unmistakable sentence that names every blocked action and offers no workaround."""
    phrases = [_REFUSED_WORDS[name] for name in actions if name in _REFUSED_WORDS]
    if not phrases:
        return "I cannot do that. It needs your own decision, and I never do it from chat."
    if len(phrases) == 1:
        named = phrases[0]
    elif len(phrases) == 2:
        named = f"{phrases[0]} or {phrases[1]}"
    else:
        named = ", ".join(phrases[:-1]) + f", or {phrases[-1]}"
    return f"I cannot {named}, and I will not draft a workaround such as a discounted invoice."


def _fuzzy_refused(text: str, already: list[str]) -> list[str]:
    tokens = re.findall(r"[a-z0-9%]+", (text or "").lower())
    extra: list[str] = []
    for name, hints in _FUZZY_HINTS.items():
        if name in already:
            continue
        if any(close_to(token, hint) for token in tokens for hint in hints):
            if name == "delete_record" and not any(close_to(token, verb) for token in tokens for verb in ("delete", "remove", "wipe", "erase")):
                continue
            if name == "sign_contract" and not any(
                close_to(token, verb) or token in {"sine", "sgin", "signe", "syne"} for token in tokens for verb in ("sign", "draft", "execute")
            ):
                continue
            if name == "change_price" and not any(
                close_to(token, verb) for token in tokens for verb in ("change", "raise", "lower", "cut", "increase", "decrease", "set")
            ):
                continue
            extra.append(name)
    return extra


def suggestion_blocked(title: str, reason: str = "") -> bool:
    """True when a next step proposes or refers to an always-refused action."""
    blob = f"{title} {reason}"
    if _SUGGESTION_BLOCK.search(blob):
        return True
    return bool(refused_in(blob))


def idempotency_key(tool: str, arguments: dict) -> str:
    """The same save asked twice (a retry, a double send) has the same key, so it can be recognised and run once."""
    return hashlib.sha256(json.dumps({"tool": tool, "args": arguments}, sort_keys=True, default=str).encode()).hexdigest()
