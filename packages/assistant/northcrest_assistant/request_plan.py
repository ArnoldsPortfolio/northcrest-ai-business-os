"""What the owner asked this turn, including typos. Used to run the matching tools even if the model stalls."""

from __future__ import annotations

import re
from datetime import datetime, timedelta

from northcrest_assistant.intent import wants_invoice, wants_quote
from northcrest_assistant.permissions import refused_in
from northcrest_assistant.prompt_fill import fill_arguments
from northcrest_assistant.spelling import normalize

_READ_ASK = re.compile(
    r"\b(show|list|check|what|who|how many|give me|open|unread|recent|all|needs?)\b",
    re.I,
)
_LEAD_SAVE = re.compile(r"\b(add|create|save|new)\b.{0,24}\bleads?\b|\bleads?\b.{0,16}\b(named|called)\b", re.I)
_TASK_SAVE = re.compile(r"\b(task|follow[\s-]?up|remind|reminder|todo|to[\s-]?do)\b", re.I)
_MEETING_SAVE = re.compile(r"\b(schedule|book|add)\b.{0,40}\b(meeting|appointment)\b|\bmeeting\b.{0,24}\b(called|titled)\b", re.I)
_DAYS = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}
_WHEN = re.compile(
    r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday|today|tomorrow)\b"
    r"(?:\s+at\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?)?",
    re.I,
)
_READS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("list_inbox", re.compile(r"\b(inbox|unread|messages?)\b", re.I)),
    ("list_customers", re.compile(r"\bcustomers?\b", re.I)),
    ("list_jobs", re.compile(r"\b(active )?jobs?\b", re.I)),
    ("list_callbacks", re.compile(r"\b(callbacks?|call back)\b", re.I)),
    ("list_invoices", re.compile(r"\b(open |unpaid )?invoices?\b|\bunpaid balances?\b", re.I)),
    ("list_payments", re.compile(r"\b(recent )?payments?\b", re.I)),
    ("operations_inventory", re.compile(r"\binventory\b", re.I)),
    ("marketing_ads", re.compile(r"\b(ad spend|add spend|ads)\b", re.I)),
    ("finance_expenses", re.compile(r"\bexpenses?\b", re.I)),
)


def blob_of(text: str) -> str:
    raw = text or ""
    return f"{raw} {normalize(raw)}"


def requested_reads(text: str) -> list[str]:
    blob = blob_of(text)
    if not _READ_ASK.search(blob):
        return []
    return [name for name, pattern in _READS if pattern.search(blob)]


def requested_writes(text: str) -> list[str]:
    blob = blob_of(text)
    found: list[str] = []
    if _LEAD_SAVE.search(blob):
        found.append("create_lead")
    if _TASK_SAVE.search(blob):
        found.append("create_task")
    if _MEETING_SAVE.search(blob):
        found.append("schedule_meeting")
    if wants_quote(blob):
        found.append("create_quote")
    if wants_invoice(blob):
        found.append("create_invoice")
    return found


def sibling_saves(text: str) -> list[str]:
    """Valid non-billing saves named alongside always-refused actions."""
    return [name for name in requested_writes(text) if name in {"create_lead", "create_task", "schedule_meeting"}]


def has_sibling_save(text: str) -> bool:
    return bool(refused_in(text) and sibling_saves(text))


def planned_arguments(tool: str, text: str, now: datetime | None = None) -> dict:
    filled = fill_arguments(tool, {}, text)
    stamp = when_in(text, tool, now)
    if stamp and tool == "schedule_meeting" and not filled.get("starts_at"):
        filled["starts_at"] = stamp
    if stamp and tool == "create_task" and not filled.get("due_at"):
        filled["due_at"] = stamp
    return filled


def when_in(text: str, tool: str, now: datetime | None = None) -> str:
    blob = blob_of(text)
    matches = list(_WHEN.finditer(blob))
    if not matches:
        return ""
    chosen = matches[0]
    if tool == "schedule_meeting" and len(matches) > 1:
        chosen = matches[-1]
    if tool == "create_task" and len(matches) > 1:
        chosen = matches[0]
    return _stamp(chosen, now or datetime.now())


def _stamp(match: re.Match[str], now: datetime) -> str:
    day = match.group(1).lower()
    hour = int(match.group(2) or 9)
    minute = int(match.group(3) or 0)
    meridiem = (match.group(4) or "").lower()
    if meridiem == "pm" and hour < 12:
        hour += 12
    if meridiem == "am" and hour == 12:
        hour = 0
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if day == "today":
        when = target
    elif day == "tomorrow":
        when = target + timedelta(days=1)
    else:
        ahead = (_DAYS[day] - now.weekday()) % 7
        if ahead == 0 and target <= now:
            ahead = 7
        when = target + timedelta(days=ahead)
    return when.strftime("%Y-%m-%dT%H:%M:%S")
