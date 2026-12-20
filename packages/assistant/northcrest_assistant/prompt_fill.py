"""Fill save-tool arguments from details the owner already typed, so the model does not re-ask."""

import re

from northcrest_assistant.email_check import normalize_email, valid_email
from northcrest_assistant.spelling import normalize

_PHONE = re.compile(r"(?:\+?1[\s.-]?)?(?:\(?\d{3}\)?[\s.-]?)\d{3}[\s.-]?\d{4}")
_COMPANY = re.compile(r"\bfrom\s+([A-Z][\w&.'-]*(?:\s+[A-Z][\w&.'-]*){0,4})", re.I)
_NAMED = re.compile(r"\b(?:named|called)\s+([A-Z][\w.'-]+(?:\s+[A-Z][\w.'-]+){0,3})")
_DURATION = re.compile(r"\b(\d+)\s*(?:-| )?minutes?\b", re.I)
_TITLE_CALLED = re.compile(r"\b(?:called|titled|named)\s+(.+?)(?:\.|$)", re.I)
_EMAIL = re.compile(r"\b[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}\b", re.I)


def last_user_text(messages: list[dict]) -> str:
    for item in reversed(messages):
        if item.get("role") == "user" and item.get("content"):
            return str(item["content"])
    return ""


def fill_arguments(tool: str, arguments: dict, user_text: str) -> dict:
    """Copy missing fields from the owner's words. Never overwrite a value the model already set."""
    filled = dict(arguments)
    text = user_text or ""
    repaired = normalize(text)
    if tool == "create_lead":
        _fill_lead(filled, text)
        if not str(filled.get("name") or "").strip():
            _fill_lead(filled, repaired)
    elif tool == "schedule_meeting":
        _fill_meeting(filled, text)
    elif tool == "create_task":
        _fill_task(filled, repaired or text)
    elif tool in {"create_invoice", "create_quote", "add_contact"}:
        _fill_email(filled, text)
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
    _fill_email(filled, user_text)


def _fill_email(filled: dict, user_text: str) -> None:
    if str(filled.get("email") or "").strip():
        return
    match = _EMAIL.search(user_text or "")
    if match and valid_email(match.group(0)):
        filled["email"] = normalize_email(match.group(0))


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
