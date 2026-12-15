"""Map, check, and dedupe one spreadsheet row. Does not write."""

from datetime import datetime
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from northcrest_core.consent import address_key

from northcrest_imports.fields import CLAIM_HEADERS, STAGES, VISIT_STATUSES, fields_for

_BLOCKED_HEADERS = frozenset({"tenant", "tenant_id", "company", "slug"})


class ColumnMap:
    """Apply a closed mapping. Tenant and consent columns are never fields."""

    def apply(self, target: str, mapping: dict[str, str], row: dict[str, str]) -> tuple[dict[str, str], str, list[str]]:
        allowed = fields_for(target)
        fields: dict[str, str] = {}
        claim = ""
        ignored: list[str] = []
        for header, value in row.items():
            key = header.strip().lower()
            if key in CLAIM_HEADERS:
                if value:
                    claim = value
                ignored.append(header)
                continue
            if key in _BLOCKED_HEADERS:
                ignored.append(header)
                continue
            field = mapping.get(header)
            if field not in allowed:
                if header not in mapping:
                    ignored.append(header)
                continue
            fields[field] = value
        return fields, claim, ignored


class RowValidator:
    """Plain-language problems for one mapped row."""

    def __init__(self, timezone_name: str) -> None:
        self._zone = ZoneInfo(timezone_name or "America/Los_Angeles")

    def lead(self, fields: dict[str, str]) -> str:
        if not fields.get("full_name", "").strip():
            return "This row needs a name."
        if not fields.get("phone", "").strip() and not fields.get("email", "").strip():
            return "This row needs a phone number or an email."
        stage = (fields.get("stage") or "new").strip().lower()
        if stage not in STAGES:
            return "Stage must be new, talked to, quote sent, won, or lost."
        if stage == "lost" and not fields.get("lost_reason", "").strip():
            return "A lost lead needs a short reason."
        if fields.get("budget_amount") and _money(fields["budget_amount"]) is None:
            return "The budget is not a dollar amount."
        if fields.get("quote_total") and _money(fields["quote_total"]) is None:
            return "The quote amount is not a dollar amount."
        return ""

    def visit(self, fields: dict[str, str]) -> str:
        if not fields.get("technician_name", "").strip():
            return "This visit needs a technician name."
        if not fields.get("starts_at") or not fields.get("ends_at"):
            return "This visit needs a start and an end."
        start = self.when(fields["starts_at"])
        end = self.when(fields["ends_at"])
        if start is None or end is None:
            return "The start or end time could not be read."
        if end <= start:
            return "The visit ends before it starts."
        status = (fields.get("status") or "booked").strip().lower()
        if status not in VISIT_STATUSES:
            return "That visit status is not one this calendar uses."
        return ""

    def when(self, value: str) -> datetime | None:
        text = value.strip().replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            return None
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=self._zone)
        return parsed


class ContactDedupe:
    """Match full phone digits and email. A leading 1 does not match a shorter number."""

    def match(self, phone: str, email: str, known: list[dict]) -> tuple[str, str]:
        by_phone = _find(known, "phone_key", address_key("sms", phone))
        by_email = _find(known, "email_key", address_key("email", email))
        if by_phone and by_email and by_phone != by_email:
            return "", "This phone and email belong to two different people."
        return by_phone or by_email, ""


def _find(known: list[dict], key: str, value: str) -> str:
    if not value:
        return ""
    for row in known:
        if row.get(key) == value:
            return str(row["id"])
    return ""


def _money(value: str) -> Decimal | None:
    try:
        return Decimal(value.replace("$", "").replace(",", "").strip())
    except InvalidOperation:
        return None
