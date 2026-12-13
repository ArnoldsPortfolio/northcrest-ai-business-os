"""Shared checks for titles, notes, and instants."""

from datetime import datetime

from northcrest_dispatch.errors import DispatchRejected


def clean_title(value: object) -> str:
    if not isinstance(value, str):
        raise DispatchRejected("A title is required")
    title = value.strip()
    if not title:
        raise DispatchRejected("A title is required")
    if len(title) > 160:
        raise DispatchRejected("The title is too long")
    return title


def clean_text(value: object, limit: int, label: str) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise DispatchRejected(f"{label} must be text")
    text = value.strip()
    if len(text) > limit:
        raise DispatchRejected(f"{label} is too long")
    return text


def clean_instant(value: object, label: str) -> datetime:
    if not isinstance(value, datetime):
        raise DispatchRejected(f"{label} needs a time")
    if value.tzinfo is None:
        raise DispatchRejected(f"{label} needs a time zone")
    return value
