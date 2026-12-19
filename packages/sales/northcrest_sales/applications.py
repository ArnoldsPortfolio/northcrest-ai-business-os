"""Sign-up intake: what a new client tells us so we can set up their system. Checking only; saving lives in the database layer."""

import re

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
STATUSES = ("new", "contacted", "approved", "declined")
LIMITS = {
    "company_name": 120,
    "contact_name": 120,
    "email": 200,
    "phone": 40,
    "industry": 80,
    "team_size": 40,
    "timezone": 60,
    "current_tools": 600,
    "wants": 1500,
}


class ApplicationRejected(ValueError):
    """The form is not complete or not valid. The message is plain enough to show the visitor."""


def clean_application(raw: dict) -> dict:
    """Trim every field, cut it to its limit, and require a company, a name and a working email."""
    out = {
        name: " ".join(str(raw.get(name) or "").split())[:limit] if name not in ("current_tools", "wants") else str(raw.get(name) or "").strip()[:limit]
        for name, limit in LIMITS.items()
    }
    if not out["company_name"]:
        raise ApplicationRejected("Add your company name.")
    if not out["contact_name"]:
        raise ApplicationRejected("Add your name.")
    if not _EMAIL.match(out["email"]):
        raise ApplicationRejected("Add an email address we can reach you at.")
    out["email"] = out["email"].lower()
    return out
