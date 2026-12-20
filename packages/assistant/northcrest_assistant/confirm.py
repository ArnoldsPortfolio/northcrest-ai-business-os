"""Invoice drafts wait for a Yes. The reply must describe that wait, never a finished save."""

import re

_CLAIMED = re.compile(
    r"\b(i (created|saved|drafted|made) the invoice|invoice (is|was) (created|saved|drafted)|created the invoice)\b",
    re.I,
)


def pending_reply(customer: str, total: object, email: str = "", description: str = "") -> str:
    who = customer.strip() or "this customer"
    amount = str(total or "").strip()
    money = f"${amount}" if amount and not str(amount).startswith("$") else (amount or "this amount")
    mail = f" ({email})" if email.strip() else ""
    work = f" for {description.strip()}" if description.strip() else ""
    return f"Create a {money} draft invoice for {who}{mail}{work}? Yes or no."


def honest_pending(reply: str, customer: str = "", total: object = "") -> str:
    """Drop a false 'invoice created' claim while the draft is still waiting."""
    text = (reply or "").strip()
    if _CLAIMED.search(text) or not text:
        return pending_reply(customer, total)
    if "yes or no" not in text.lower() and "save it" not in text.lower():
        return f"{text} {pending_reply(customer, total)}".strip()
    return text


def honest_saves(reply: str, ran: list[dict], requested: list[str]) -> str:
    """Never promise a save that did not run. Report only what the tools returned."""
    done = {str(row.get("tool") or "") for row in ran if str(row.get("state") or "") == "done"}
    missing = [name for name in requested if name not in done and name != "create_invoice"]
    text = (reply or "").strip()
    if not missing:
        return text
    if not re.search(r"\bI will\b", text, re.I):
        return text
    labels = {
        "create_lead": "the lead",
        "create_task": "the task",
        "schedule_meeting": "the meeting",
        "create_quote": "the quote",
    }
    missed = ", ".join(labels.get(name, name.replace("_", " ")) for name in missing)
    saved = [labels[name] for name in ("create_lead", "create_task", "schedule_meeting") if name in done]
    if saved:
        return f"Saved {', '.join(saved)}. I could not save {missed}."
    return f"I could not save {missed}."
