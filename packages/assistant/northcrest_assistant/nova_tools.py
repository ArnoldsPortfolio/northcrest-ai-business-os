"""Two more things the owner can ask for in chat: an email to themselves, and a monthly revenue goal.

Mail goes only to the owner's own sign-in address, so asking for it is the permission. Mail to anyone else still waits for a confirm card."""

from decimal import Decimal, InvalidOperation
from typing import Protocol

from northcrest_assistant.schemas import ToolSpec

EMAIL_TOOL = "email_me"
GOAL_TOOL = "set_revenue_goal"
_SUBJECT_MAX = 160
_BODY_MAX = 8000

EMAIL_RULES = (
    "Emailing the owner: when the owner asks you to email them something (their schedule, a summary, a list, a quote of the day), call email_me yourself. "
    "It goes to the owner's own address, so do not ask to confirm. "
    "Write the whole email yourself in plain text: a short subject, then the body. For a schedule, call upcoming_schedule first and put every item in the "
    "body. "
    "Never say an email was sent unless email_me returned sent true. "
    "If it returns sent false, say why in one sentence. Email for any other person still needs the owner's tap on a confirm card."
)
GOAL_RULES = (
    "Revenue goal: when the owner states a monthly revenue goal, call set_revenue_goal with the dollar amount. "
    "When they ask about revenue, call revenue_snapshot and give revenue, number of sales, new leads and percent of the goal. "
    "If no goal is set, say so and offer to save one."
)

EMAIL_SPEC = ToolSpec(
    EMAIL_TOOL,
    "Send an email to the owner's own address. Plain text. Not for anyone else.",
    {
        "type": "object",
        "properties": {"subject": {"type": "string"}, "body": {"type": "string"}},
        "required": ["subject", "body"],
        "additionalProperties": False,
    },
)
GOAL_SPEC = ToolSpec(
    GOAL_TOOL,
    "Save the company's monthly revenue goal in dollars. It shows on the Home page.",
    {"type": "object", "properties": {"amount": {"type": "number"}}, "required": ["amount"], "additionalProperties": False},
)


class MailDesk(Protocol):
    def configured(self) -> bool: ...

    def owner_email(self, user_id: str) -> str: ...

    def send(self, to: str, subject: str, body: str) -> None: ...


class GoalSetter(Protocol):
    def set_goal(self, amount: Decimal | None) -> None: ...


def clean_email(args: dict) -> tuple[dict, str]:
    subject = " ".join(str(args.get("subject") or "").split())[:_SUBJECT_MAX]
    body = str(args.get("body") or "").strip()[:_BODY_MAX]
    if not subject:
        return {}, "The email needs a subject. Write a short one."
    if not body:
        return {}, "The email needs a body. Write what the owner asked for."
    return {"subject": subject, "body": body}, ""


def clean_goal(args: dict) -> tuple[Decimal | None, str]:
    try:
        amount = Decimal(str(args.get("amount")))
    except (InvalidOperation, ValueError):
        return None, "Ask the owner for the goal as a dollar amount, like 50000."
    if not amount.is_finite() or amount <= 0 or amount > Decimal("1000000000"):
        return None, "The goal must be above zero. Ask the owner for the dollar amount."
    return amount.quantize(Decimal("0.01")), ""
