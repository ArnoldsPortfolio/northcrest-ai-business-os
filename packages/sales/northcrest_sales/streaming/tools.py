"""Four caller tools. The company comes from the signed call, never from the model."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from northcrest_sales.intake import clean_phone
from northcrest_sales.streaming.slots import filter_hint, free_slots, open_windows, spoken_time
from northcrest_sales.streaming.token import StreamClaims
from northcrest_sales.voice import is_urgent

logger = logging.getLogger(__name__)
_ASK = "Ask for their name and what they need before saving."


class CallerTools:
    def __init__(self, voice, booking, intake, claims: StreamClaims, notify, transfer=None, contacts=None, now=None) -> None:
        self._voice = voice
        self._booking = booking
        self._intake = intake
        self._contacts = contacts
        self._claims = claims
        self._notify = notify or (lambda title, body, href: None)
        self._transfer = transfer
        self._now = now or (lambda: datetime.now(timezone.utc))

    def dispatch(self, name: str, arguments: dict | None) -> str:
        args = arguments if isinstance(arguments, dict) else {}
        if name == "check_slots":
            return self.check_slots(args)
        if name == "book_appointment":
            return self.book_appointment(args)
        if name == "capture_lead":
            return self.capture_lead(args)
        if name == "transfer_call":
            return self.transfer_call(args)
        return _json({"ok": False, "say": "That action is not available on this call."})

    def check_slots(self, arguments: dict) -> str:
        offered = self._offered()
        if not offered:
            return _json({"ok": True, "slots": [], "say": "Nothing is open in the next few days. Offer to take a message."})
        picked = filter_hint(offered, str(arguments.get("day_hint") or ""), self._zone())
        public = [{"slot_id": slot["slot_id"], "spoken": slot["spoken"], "with": slot["technician_name"]} for slot in picked]
        return _json({"ok": True, "slots": public, "say": "Offer these times and no others."})

    def book_appointment(self, arguments: dict) -> str:
        slot_id = str(arguments.get("slot_id") or "").strip()
        name = str(arguments.get("name") or "").strip()
        problem = str(arguments.get("problem") or "").strip()
        if not slot_id or not name or not problem:
            return _json({"ok": False, "say": "Ask which time, their name, and what they need."})
        match = next((slot for slot in self._offered() if slot["slot_id"] == slot_id), None)
        if match is None or not self._booking.technician_open(match["technician_id"]):
            return _json({"ok": False, "say": "That time is no longer open. Check the slots again."})
        saved = self._save_caller(name, problem)
        if saved is None:
            return _json({"ok": False, "say": "I could not save their details. Ask for the name again."})
        visit = self._booking.insert_visit(saved["contact_id"], match["technician_id"], match["starts_at"], match["ends_at"], problem)
        if visit is None:
            return _json({"ok": False, "say": "That time was just taken. Check the slots again."})
        self._voice.update_call(self._claims.call_sid, outcome="lead_saved", lead_id=saved["lead_id"], urgent=saved["urgent"])
        return _json({"ok": True, "appointment_id": visit, "lead_id": saved["lead_id"], "say": f"Booked {match['spoken']}."})

    def capture_lead(self, arguments: dict) -> str:
        name = str(arguments.get("name") or "").strip()
        problem = str(arguments.get("problem") or "").strip()
        if not name or not problem:
            return _json({"ok": False, "say": _ASK})
        phone = _callback(arguments.get("phone"), self._claims.from_number)
        saved = self._save_caller(name, problem, phone)
        if saved is None:
            return _json({"ok": False, "say": "I could not save that. Ask for a callback number."})
        say = "Their details are saved." if saved["created"] else "We already have their details for this call."
        return _json({"ok": True, "lead_id": saved["lead_id"], "say": say})

    def transfer_call(self, arguments: dict) -> str:
        settings = self._voice.settings()
        number = str(settings.get("transfer_number") or "")
        summary = str(arguments.get("summary") or "")
        emergency = bool(arguments.get("emergency")) or is_urgent(summary, str(settings.get("emergency_words") or ""))
        if not number:
            return _json({"ok": False, "say": "Nobody is available to take the call. Offer to take a message."})
        if self._claims.after_hours and not emergency:
            return _json({"ok": False, "say": "The office is closed. Offer to take a message."})
        if self._transfer is None:
            return _json({"ok": False, "say": "I cannot connect the call right now. Offer to take a message."})
        try:
            self._transfer.transfer(self._claims.call_sid, number)
        except Exception:  # noqa: BLE001 — the caller hears a sentence; the provider error stays in the log
            logger.exception("call transfer failed")
            return _json({"ok": False, "say": "I could not connect the call. Offer to take a message."})
        self._voice.update_call(self._claims.call_sid, outcome="transferred", urgent=emergency)
        if emergency:
            self._notify("Urgent call", "A caller reported an emergency and was connected", "/sales")
        return _json({"ok": True, "say": "Connecting them now."})

    def _offered(self) -> list[dict]:
        tenant = self._voice.tenant()
        settings = self._voice.settings()
        zone = str(tenant.get("timezone") or "America/Los_Angeles")
        windows = open_windows(self._now(), zone, settings)
        if not windows:
            return []
        slots = free_slots(windows, self._booking.technicians(), self._booking.busy(windows[0][0], windows[-1][1]))
        for slot in slots:
            slot["spoken"] = spoken_time(slot["starts_at"], zone)
        return slots

    def _zone(self) -> str:
        return str(self._voice.tenant().get("timezone") or "America/Los_Angeles")

    def _save_caller(self, name: str, problem: str, phone: str | None = None) -> dict | None:
        settings = self._voice.settings()
        urgent = is_urgent(problem, str(settings.get("emergency_words") or ""))
        text = ("URGENT: " if urgent else "") + problem
        number = phone or self._claims.from_number
        result = self._intake.ingest(
            None,
            "phone",
            {"name": name, "phone": number, "problem": text},
            "Phone call",
            external_id=f"call:{self._claims.call_sid}",
        )
        if not result.get("lead_id"):
            self._voice.update_call(self._claims.call_sid, outcome="no_details", urgent=urgent)
            return None
        contact_id = self._contact_id(number)
        self._voice.update_call(
            self._claims.call_sid,
            outcome="lead_saved",
            lead_id=result["lead_id"],
            urgent=urgent,
            answers=[{"step": 0, "text": text}, {"step": 1, "text": name}],
        )
        if urgent:
            self._notify("Urgent call", "A caller reported an emergency", "/sales")
        return {"lead_id": result["lead_id"], "contact_id": contact_id, "urgent": urgent, "created": result.get("outcome") == "created"}

    def _contact_id(self, number: str) -> str | None:
        if self._contacts is None:
            return None
        return self._contacts.contact_by(clean_phone(number), "")


def _callback(value: object, fallback: str) -> str:
    digits = clean_phone(value)
    return f"+{digits}" if digits else fallback


def _json(payload: dict) -> str:
    return json.dumps(payload)
