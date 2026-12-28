"""Staff add a lead by hand and book a visit for a lead. The confirmation text follows from the booking (see texting.py).

A lead typed in by staff gets texting consent only when the box "They said it is OK to text them" is ticked. Nothing is assumed."""

import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from northcrest_sales.access import SalesAccess
from northcrest_sales.errors import SalesForbidden, SalesNotFound, SalesRejected

SOURCE = "Entered by staff"
# [Placeholder: counsel to review this consent wording]
CONSENT_TEXT = "Staff recorded that the customer agreed to receive texts about their request. [Placeholder: counsel to review this consent wording]"
MIN_MINUTES, MAX_MINUTES, DEFAULT_MINUTES = 15, 480, 60


def _when(value: object, zone: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        raise SalesRejected("Pick a date and time for the visit") from None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=ZoneInfo(zone or "America/Los_Angeles"))


class LeadEntry:
    def __init__(self, intake, store, now=None) -> None:
        self._intake = intake
        self._store = store
        self._access = SalesAccess()
        self._now = now or (lambda: datetime.now(timezone.utc))

    def _allow(self, role: str) -> None:
        reason = self._access.refusal(role)
        if reason:
            raise SalesForbidden(reason)

    def options(self, role: str) -> dict:
        self._allow(role)
        return {"technicians": [{"id": str(row["id"]), "name": row["full_name"]} for row in self._store.technicians()]}

    def add(self, role: str, raw: dict) -> dict:
        self._allow(role)
        wants_text = raw.get("sms_consent") is True
        lead = {
            "name": raw.get("name"),
            "phone": raw.get("phone"),
            "email": raw.get("email"),
            "problem": raw.get("problem"),
            "postal_code": raw.get("postal_code"),
            "sms_consent": wants_text,
            "consent_text": CONSENT_TEXT if wants_text else "",
        }
        visit = raw.get("visit_at")
        if visit and not raw.get("technician_id"):
            raise SalesRejected("Choose who goes on the visit")
        if not str(raw.get("name") or "").strip():
            raise SalesRejected("Enter the person's name")
        result = self._intake.ingest(None, "manual", lead, SOURCE, external_id=f"manual:{uuid.uuid4().hex}")
        if result["outcome"] == "rejected":
            raise SalesRejected(result["reason"])
        out = {"lead_id": result["lead_id"], "message": "Lead added", "consent": result["reason"]}
        if visit:
            out["visit"] = self.book_visit(role, result["lead_id"], {"starts_at": visit, "technician_id": raw.get("technician_id")})
            out["message"] = "Lead added and visit booked"
        return out

    def book_visit(self, role: str, lead_id: str, raw: dict) -> dict:
        self._allow(role)
        lead = self._store.lead_with_contact(lead_id) or self._missing()
        tenant = self._store.tenant()
        starts = _when(raw.get("starts_at"), tenant["timezone"])
        try:
            minutes = int(raw.get("minutes") or DEFAULT_MINUTES)
        except (TypeError, ValueError):
            raise SalesRejected("The visit length must be a number of minutes") from None
        if not MIN_MINUTES <= minutes <= MAX_MINUTES:
            raise SalesRejected("A visit lasts between 15 minutes and 8 hours")
        if starts <= self._now():
            raise SalesRejected("Pick a time that has not happened yet")
        technicians = {str(row["id"]) for row in self._store.technicians()}
        technician = str(raw.get("technician_id") or "")
        if technician not in technicians:
            raise SalesRejected("Choose who goes on the visit")
        ends = starts + timedelta(minutes=minutes)
        if self._store.visit_clash(technician, starts, ends):
            raise SalesRejected("That technician is already booked then. Pick another time or another person.")
        title = (lead["problem"] or "Visit").split("|")[0].strip()[:120] or "Visit"
        visit_id = self._store.insert_visit(str(lead["contact_id"]), technician, starts, ends, title)
        return {"id": visit_id, "starts_at": starts, "ends_at": ends, "message": "Visit booked"}

    @staticmethod
    def _missing():
        raise SalesNotFound("That lead was not found")
