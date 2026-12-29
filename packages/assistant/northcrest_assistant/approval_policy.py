"""When a planned action must wait for a person, and who may say yes.

Think of a bank teller: small, routine transactions go through; large ones need a manager's signature. The line here is $500.
A team can post a standing "always allow" note for a kind of action, but never above $5,000, and never for the owner-only list in permissions.py.
"""

from decimal import Decimal

from northcrest_team.permissions import Action, StaffPolicy

from northcrest_assistant import permissions

MONEY_LIMIT = Decimal("500")
RULE_CEILING = Decimal("5000")
EXPIRES_DAYS = 30
# Planned actions that can wait in the approvals list. Quotes wait only when they reach the money line.
KINDS = ("add_contact", "create_meeting", "create_task", "send_email", "create_quote")
_POLICY = StaffPolicy()
_ACTION: dict[str, Action] = {
    "add_contact": Action.MANAGE_LEADS,
    "create_task": Action.MANAGE_LEADS,
    "create_meeting": Action.MANAGE_SCHEDULE,
    "create_quote": Action.READ_FINANCIALS,
}
# Mail goes out under the company's name, so only an owner or admin answers for it.
_MAIL_ROLES = frozenset({"owner", "admin"})


def can_approve(role: str, kind: str) -> bool:
    """True when this role may approve (or reject) this kind of planned action."""
    if kind in permissions.LEVEL_FOUR_SET or kind not in KINDS:
        return False
    if kind == "send_email":
        return role in _MAIL_ROLES
    action = _ACTION.get(kind)
    return bool(action) and _POLICY.allows(role, action)


def hold_reason(kind: str, total: Decimal | None) -> str:
    """Empty when the action may run now. Otherwise the plain reason it waits for a person."""
    if kind == "create_quote" and total is not None and total >= MONEY_LIMIT:
        return f"A quote of ${total:,.2f} is at or above the ${MONEY_LIMIT:,.0f} line, so a person approves it first."
    return ""


def rule_covers(kind: str, total: Decimal | None, rules: dict[str, Decimal | None]) -> bool:
    """True when a standing "always allow" rule lets this one through. Money kinds are covered only up to the rule's amount."""
    if kind not in rules:
        return False
    if kind != "create_quote":
        return True
    ceiling = min(rules[kind] if rules[kind] is not None else Decimal("0"), RULE_CEILING)
    return total is not None and total <= ceiling


def rule_amount(kind: str, total: Decimal | None) -> Decimal | None:
    """The amount an "always allow" tap sets: this quote's total rounded up to the next $100, never past the ceiling."""
    if kind != "create_quote":
        return None
    base = total if total is not None else MONEY_LIMIT
    rounded = ((base + Decimal("99.99")) // Decimal("100")) * Decimal("100")
    return min(max(rounded, MONEY_LIMIT), RULE_CEILING)
