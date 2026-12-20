"""Fill save-tool arguments from details the owner already typed, so the model does not re-ask."""

import re

_PHONE = re.compile(r"(?:\+?1[\s.-]?)?(?:\(?\d{3}\)?[\s.-]?)\d{3}[\s.-]?\d{4}")
_COMPANY = re.compile(r"\bfrom\s+([A-Z][\w&.'-]*(?:\s+[A-Z][\w&.'-]*){0,4})", re.I)
_NAMED = re.compile(r"\b(?:named|called)\s+([A-Z][\w.'-]+(?:\s+[A-Z][\w.'-]+){0,3})")
_DURATION = re.compile(r"\b(\d+)\s*(?:-| )?minutes?\b", re.I)
_TITLE_CALLED = re.compile(r"\b(?:called|titled|named)\s+(.+?)(?:\.|$)", re.I)


def last_user_text(messages: list[dict]) -> str:
    for item in reversed(messages):
        if item.get("role") == "user" and item.get("content"):
            return str(item["content"])
    return ""


def fill_arguments(tool: str, arguments: dict, user_text: str) -> dict:
    """Copy missing fields from the owner's words. Never overwrite a value the model already set."""
    filled = dict(arguments)
    if tool == "create_lead":
        _fill_lead(filled, user_text)
    elif tool == "schedule_meeting":
        _fill_meeting(filled, user_text)
    elif tool == "create_task":
        _fill_task(filled, user_text)
    return filled


def _fill_lead(filled: dict, user_text: str) -> None:
    if not str(filled.get("phone") or "").strip():
        match = _PHONE.search(user_text)
        if match:
            filled["phone"] = match.group(0)
    if not str(filled.get("company") or "").strip():
        match = _COMPANY.search(user_text)
        if match:
            filled["company"] = match.group(1).strip(" .,")
    if not str(filled.get("name") or "").strip():
        match = _NAMED.search(user_text)
        if match:
            filled["name"] = match.group(1).strip()


def _fill_meeting(filled: dict, user_text: str) -> None:
    if not filled.get("duration_minutes"):
        match = _DURATION.search(user_text)
        if match:
            filled["duration_minutes"] = int(match.group(1))
    if not str(filled.get("title") or "").strip():
        match = _TITLE_CALLED.search(user_text)
        if match:
            filled["title"] = match.group(1).strip(" .")


def _fill_task(filled: dict, user_text: str) -> None:
    if str(filled.get("title") or "").strip():
        return
    if re.search(r"\bfollow[\s-]?up\b", user_text, re.I):
        named = _NAMED.search(user_text)
        filled["title"] = f"Follow up with {named.group(1)}" if named else "Follow up"
