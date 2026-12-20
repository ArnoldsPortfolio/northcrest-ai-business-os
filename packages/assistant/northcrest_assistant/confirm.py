"""Invoice drafts wait for a Yes. The reply must describe that wait, never a finished save."""

import re

_CLAIMED = re.compile(
    r"\b(i (created|saved|drafted|made) the invoice|invoice (is|was) (created|saved|drafted)|created the invoice)\b",
    re.I,
)


def pending_reply(customer: str, total: object) -> str:
    who = customer.strip() or "this customer"
    amount = str(total or "").strip()
    money = f" for {amount}" if amount else ""
    return f"The draft invoice{money} for {who} is ready to save. Save it now? Yes or no."


def honest_pending(reply: str, customer: str = "", total: object = "") -> str:
    """Drop a false 'invoice created' claim while the draft is still waiting."""
    text = (reply or "").strip()
    if _CLAIMED.search(text) or not text:
        return pending_reply(customer, total)
    if "yes or no" not in text.lower() and "save it" not in text.lower():
        return f"{text} {pending_reply(customer, total)}".strip()
    return text
