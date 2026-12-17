"""Automation settings for the invoice desk. Every automation is optional and shows its own status."""

from northcrest_invoicing.errors import InvoicingRejected

DEFAULTS: dict = {
    "reminders": {"on": True, "before_days": [3], "after_days": [3, 7, 14]},
    "recurring": {"on": True},
    "capture": {"on": True},
    "routing": {"on": True, "approver_user_id": None, "large_amount": 5000, "large_approver_user_id": None},
    "matching": {"on": True},
    "flagging": {"on": True},
    "reconcile": {"on": False},
}

LABELS = {
    "reminders": ("Customer reminders", "Remind customers before and after the due date. Stops the moment a payment is recorded."),
    "recurring": ("Recurring invoices", "Create invoices on the schedules you set up. New ones start as drafts for you to send."),
    "capture": ("Supplier invoice capture", "Read the supplier, number, total, due date and PO from pasted or uploaded invoice text."),
    "routing": ("Approval routing", "Send supplier invoices to the right approver. Large ones go to a second person."),
    "matching": ("Purchase order matching", "Match supplier invoices to a purchase order or expense when the PO number is exact."),
    "flagging": ("Duplicate and mismatch flags", "Flag duplicates, totals that do not match, and missing fields. These always wait for a person."),
    "reconcile": ("Payment reconciliation", "Apply an incoming payment when exactly one open invoice has that balance. Anything less certain goes to review."),
}


def merged(stored: dict) -> dict:
    out = {}
    for key, default in DEFAULTS.items():
        piece = stored.get(key) if isinstance(stored.get(key), dict) else {}
        out[key] = {**default, **{name: piece[name] for name in default if name in piece}}
    return out


def clean_save(raw: dict, current: dict, people_ids: set[str]) -> dict:
    """Only known keys with the right types get through."""
    out = merged(current)
    for key in DEFAULTS:
        piece = raw.get(key)
        if not isinstance(piece, dict):
            continue
        if "on" in piece:
            out[key]["on"] = bool(piece["on"])
        if key == "reminders":
            out[key]["before_days"] = _days(piece.get("before_days", out[key]["before_days"]))
            out[key]["after_days"] = _days(piece.get("after_days", out[key]["after_days"]))
        if key == "routing":
            out[key] = _routing(piece, out[key], people_ids)
    return out


def _days(value: object) -> list[int]:
    if not isinstance(value, list) or len(value) > 6:
        raise InvoicingRejected("Reminder days must be a short list of numbers")
    try:
        days = sorted({int(item) for item in value})
    except (TypeError, ValueError):
        raise InvoicingRejected("Reminder days must be numbers") from None
    if any(day < 0 or day > 90 for day in days):
        raise InvoicingRejected("Reminder days must be between 0 and 90")
    return days


def _routing(piece: dict, current: dict, people_ids: set[str]) -> dict:
    out = dict(current)
    for key in ("approver_user_id", "large_approver_user_id"):
        if key in piece:
            value = piece[key] or None
            if value is not None and str(value) not in people_ids:
                raise InvoicingRejected("Choose an approver from your team")
            out[key] = value
    if "large_amount" in piece:
        try:
            amount = float(piece["large_amount"])
        except (TypeError, ValueError):
            raise InvoicingRejected("The large-invoice amount must be a number") from None
        if amount < 0 or amount > 10_000_000:
            raise InvoicingRejected("The large-invoice amount is out of range")
        out["large_amount"] = amount
    return out
