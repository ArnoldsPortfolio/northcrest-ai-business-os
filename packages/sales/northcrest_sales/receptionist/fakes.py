"""In-memory tool fakes. Booking stays off unless a test turns it on."""

from __future__ import annotations

FAKE_SLOTS = (
    {"slot_id": "slot-a", "spoken": "Tuesday at 9 AM"},
    {"slot_id": "slot-b", "spoken": "Tuesday at 1 PM"},
    {"slot_id": "slot-c", "spoken": "Wednesday at 10 AM"},
)


class FakeAvailability:
    def get_availability(self, job_type: str, address: str, earliest_date: str) -> dict:
        slots = [{"slot_id": row["slot_id"], "spoken": row["spoken"]} for row in FAKE_SLOTS[:2]]
        return {
            "ok": True,
            "status": "found",
            "job_type": job_type,
            "address": address,
            "earliest_date": earliest_date,
            "slots": slots,
        }


class FakeBooking:
    def __init__(self, *, enabled: bool = False, taken: set[str] | None = None) -> None:
        self.enabled = enabled
        self.taken = set(taken or ())
        self.booked: list[str] = []

    def book_appointment(self, slot_id: str, details: dict, problem: str) -> dict:
        if not self.enabled:
            return {"ok": True, "confirmed": False, "booked": False, "status": "booking_disabled"}
        if slot_id in self.taken or slot_id in self.booked:
            return {"ok": True, "confirmed": False, "booked": False, "status": "slot_taken"}
        if slot_id not in {row["slot_id"] for row in FAKE_SLOTS[:2]}:
            return {"ok": False, "confirmed": False, "booked": False, "status": "unknown_slot"}
        self.booked.append(slot_id)
        return {
            "ok": True,
            "confirmed": True,
            "booked": True,
            "status": "confirmed",
            "slot_id": slot_id,
            "problem": problem,
            "details": details,
        }


class FakeTransfer:
    def __init__(self, *, answered: bool = True, saved: bool = True) -> None:
        self.answered = answered
        self.saved = saved
        self.summaries: list[str] = []
        self.messages: list[dict] = []
        self.dials = 0

    def transfer_to_human(self, reason: str, summary: str) -> dict:
        self.dials += 1
        self.summaries.append(summary)
        if self.answered:
            return {"ok": True, "answered": True, "status": "answered", "reason": reason, "summary": summary}
        return {"ok": True, "answered": False, "status": "unanswered", "reason": reason, "summary": summary}

    def take_message(self, reason: str, summary: str, callback_number: str) -> dict:
        row = {"reason": reason, "summary": summary, "callback_number": callback_number, "urgent": True}
        self.messages.append(row)
        if not self.saved:
            return {"ok": False, "saved": False, "urgent_callback": True, "status": "save_failed", **row}
        return {"ok": True, "saved": True, "urgent_callback": True, "status": "message_taken", **row}
