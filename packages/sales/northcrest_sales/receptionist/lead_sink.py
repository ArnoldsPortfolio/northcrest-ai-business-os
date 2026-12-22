"""Save what a call collected as a CRM lead. The same shape the Gather script saves, so Sales sees one kind of phone lead."""

from __future__ import annotations

import re
from typing import Protocol

_ZIP = re.compile(r"\b\d{5}\b")


class LeadSink(Protocol):
    def save(self, lead: dict) -> dict: ...


class MemoryLeadSink:
    """For tests and the off-path core. Keeps what it was given, and repeats are ignored by call id."""

    def __init__(self, *, ok: bool = True) -> None:
        self.ok = ok
        self.leads: dict[str, dict] = {}

    def save(self, lead: dict) -> dict:
        if not self.ok:
            return {"ok": False, "saved": False, "status": "save_failed"}
        self.leads.setdefault(lead["external_id"], lead)
        return {"ok": True, "saved": True, "status": "lead_saved"}


class IntakeLeadSink:
    """Writes through IntakeService.ingest. Source Phone call, id call:<sid>, so a repeat saves nothing twice."""

    def __init__(self, intake) -> None:
        self._intake = intake

    def save(self, lead: dict) -> dict:
        result = self._intake.ingest(
            None,
            "phone",
            {"name": lead["name"], "phone": lead["phone"], "problem": lead["problem"], "postal_code": lead["postal_code"]},
            "Phone call",
            external_id=lead["external_id"],
        )
        saved = bool(result.get("lead_id"))
        return {"ok": saved, "saved": saved, "status": "lead_saved" if saved else "save_failed", "lead_id": result.get("lead_id")}


def build_lead(call_sid: str, from_number: str, slots, *, urgent: bool, confirmed: bool) -> dict:
    """The lead a call produced. Missing details are left out, never invented. An unconfirmed lead says so."""
    need = slots.get("problem_summary")
    trade = slots.get("trade")
    place = slots.get("street_address") or slots.get("zip_or_area")
    problem = ("URGENT: " if urgent else "") + (f"{trade}: " if trade and need else "") + (need or "Called, left no details")
    if place:
        problem += f" | Where: {place}"
    if not confirmed:
        problem += " | The caller did not confirm these details. Check them on the callback."
    zip_code = _ZIP.search(f"{slots.get('zip_or_area')} {slots.get('street_address')}")
    return {
        "external_id": f"call:{call_sid}",
        "name": slots.get("caller_name"),
        "phone": slots.get("callback_phone") or from_number,
        "problem": problem,
        "postal_code": zip_code.group(0) if zip_code else "",
    }
