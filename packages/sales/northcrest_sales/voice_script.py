"""Deterministic booking and lead capture. Used when the model is off, slow, or refuses a turn."""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from northcrest_sales.receptionist_speech import say_markup
from northcrest_sales.voice_booking import CallerBooking
from northcrest_sales.voice_intent import (
    CallNotes,
    booked_line,
    callback_line,
    choice_index,
    classify,
    clean_name,
    declined,
    offer_prompt,
    preference_phrase,
    service_phrase,
    wants_callback,
)
from northcrest_sales.voice_xml import gather, hangup, no_input, response

MESSAGE_SAVED = "Thank you. I have your details and the team will call you back soon. Goodbye."
MISS = {
    0: "Sorry, I did not catch that. What can we help you with?",
    1: "Sorry, I did not catch that. What is your name?",
    2: "Sorry, I did not catch that. What do you need help with?",
    3: "Sorry, I did not catch that. What day and time work best?",
    4: "Sorry, I did not catch that. Say the number of a time, or say call me back.",
}


class ScriptedReceptionist:
    def __init__(self, store, intake, notify, booking, now=None, line=None) -> None:
        self._store = store
        self._notify = notify or (lambda title, body, href: None)
        self._booking = booking
        self._now = now or (lambda: datetime.now(timezone.utc))
        self._line = line or say_markup
        self._caller = CallerBooking(intake, booking) if booking is not None else None

    def _ask(self, prompt: str) -> str:
        return response(gather(self._line(prompt)), no_input())

    def _end(self, prompt: str) -> str:
        return hangup(self._line(prompt))

    def turn(self, call: dict, sid: str, heard: str, settings: dict, tenant: dict, urgent: bool) -> str:
        notes = CallNotes(call["answers"])
        step = int(call["step"])
        if step <= 0:
            return self._intent(call, sid, heard, tenant, urgent, notes)
        if step == 1:
            return self._name(call, sid, heard, tenant, urgent, notes)
        if step == 2:
            return self._service(call, sid, heard, tenant, urgent, notes)
        if step == 3:
            return self._window(call, sid, heard, tenant, urgent, notes)
        return self._choose(call, sid, heard, tenant, urgent, notes)

    def give_up(self, call: dict, sid: str) -> str:
        notes = CallNotes(call["answers"])
        if not _need(notes) and not _name(notes):
            self._store.update_call(sid, outcome="no_details")
            return self._end("Sorry, I could not hear you. Call back or text this number. Goodbye.")
        return self._callback(call, sid, notes, "Sorry, I could not hear the rest.", bool(call["urgent"]))

    def miss_prompt(self, step: int) -> str:
        return MISS.get(step, MISS[0])

    def _intent(self, call: dict, sid: str, heard: str, tenant: dict, urgent: bool, notes: CallNotes) -> str:
        if classify(heard) == "book" and self._caller is not None:
            self._remember_booking(heard, tenant, notes)
        notes.add(step=0, kind="caller", text=heard)
        self._save(sid, notes, step=1, urgent=urgent)
        return self._ask("Thanks. And what is your name?")

    def _name(self, call: dict, sid: str, heard: str, tenant: dict, urgent: bool, notes: CallNotes) -> str:
        notes.add(kind="name", text=clean_name(heard))
        notes.add(step=1, kind="caller", text=heard)
        if notes.mode() != "book":
            return self._message(call, sid, notes, urgent)
        if not notes.text("service"):
            self._save(sid, notes, step=2, urgent=urgent)
            return self._ask("What do you need help with?")
        if not notes.text("window"):
            self._save(sid, notes, step=3, urgent=urgent)
            return self._ask("What day and time work best? You can say tomorrow morning.")
        return self._offer(call, sid, notes, tenant, urgent)

    def _service(self, call: dict, sid: str, heard: str, tenant: dict, urgent: bool, notes: CallNotes) -> str:
        if wants_callback(heard):
            notes.add(step=2, kind="caller", text=heard)
            return self._callback(call, sid, notes, "No problem.", urgent)
        notes.add(kind="service", text=heard[:200])
        notes.add(step=2, kind="caller", text=heard)
        if notes.text("window"):
            return self._offer(call, sid, notes, tenant, urgent)
        self._save(sid, notes, step=3, urgent=urgent)
        return self._ask("What day and time work best? You can say tomorrow morning.")

    def _window(self, call: dict, sid: str, heard: str, tenant: dict, urgent: bool, notes: CallNotes) -> str:
        if wants_callback(heard):
            notes.add(step=3, kind="caller", text=heard)
            return self._callback(call, sid, notes, "No problem.", urgent)
        notes.add(kind="window", text=heard[:200])
        notes.add(step=3, kind="caller", text=heard)
        return self._offer(call, sid, notes, tenant, urgent)

    def _choose(self, call: dict, sid: str, heard: str, tenant: dict, urgent: bool, notes: CallNotes) -> str:
        if wants_callback(heard):
            return self._callback(call, sid, notes, "No problem.", urgent)
        offers = notes.offers()
        picked = choice_index(heard, len(offers))
        if picked is None and declined(heard):
            return self._decline(call, sid, notes, urgent)
        if picked is None:
            return self._ask("Say 1, 2, or 3 for one of those times, or say call me back.")
        return self._book(call, sid, notes, offers[picked], urgent)

    def _remember_booking(self, heard: str, tenant: dict, notes: CallNotes) -> None:
        notes.add(kind="mode", text="book")
        service = service_phrase(heard)
        if service:
            notes.add(kind="service", text=service)
        today = self._now().astimezone(ZoneInfo(tenant.get("timezone") or "America/Los_Angeles")).date()
        window = preference_phrase(heard, today)
        if window:
            notes.add(kind="window", text=window)

    def _offer(self, call: dict, sid: str, notes: CallNotes, tenant: dict, urgent: bool) -> str:
        zone = tenant.get("timezone") or "America/Los_Angeles"
        slots = self._booking.search(notes.text("service"), notes.text("window"), self._store.settings(), zone)
        if not slots:
            return self._callback(call, sid, notes, "I do not have an opening then.", urgent)
        notes.drop("offers")
        notes.add(kind="offers", slots=[slot.public() for slot in slots])
        self._save(sid, notes, step=4, urgent=urgent)
        return self._ask(offer_prompt([slot.label for slot in slots], slots[0].widened))

    def _decline(self, call: dict, sid: str, notes: CallNotes, urgent: bool) -> str:
        if notes.declines() >= 1:
            return self._callback(call, sid, notes, "No problem.", urgent)
        notes.drop("offers")
        notes.drop("declines")
        notes.add(kind="declines", count=notes.declines() + 1)
        self._save(sid, notes, step=3, urgent=urgent)
        return self._ask("What day and time work better?")

    def _book(self, call: dict, sid: str, notes: CallNotes, slot: dict, urgent: bool) -> str:
        service = notes.text("service") or "service visit"
        outcome = self._caller.place(sid, call["from_number"], _name(notes), service, slot, urgent)
        lead_id = (outcome.get("lead") or {}).get("lead_id")
        held = outcome.get("booking") or {}
        if not held.get("ok"):
            self._store.update_call(sid, outcome="lead_saved" if lead_id else "no_details", lead_id=lead_id, answers=notes.answers)
            return self._end(callback_line("I could not lock that time."))
        notes.add(kind="booked", text=str(slot.get("label") or ""), appointment_id=held["appointment_id"])
        self._store.update_call(sid, outcome="lead_saved", lead_id=lead_id, answers=notes.answers, urgent=urgent)
        if (outcome.get("lead") or {}).get("outcome") == "created":
            self._notify("Visit booked", "A caller booked a visit", "/sales")
        return self._end(booked_line(_name(notes), str(slot.get("label") or ""), service))

    def _message(self, call: dict, sid: str, notes: CallNotes, urgent: bool) -> str:
        return self._close(call, sid, notes, _need(notes) or "Called, left no details", urgent, MESSAGE_SAVED, "New call")

    def _callback(self, call: dict, sid: str, notes: CallNotes, reason: str, urgent: bool) -> str:
        problem = _need(notes) or notes.text("service") or "Callback requested"
        window = notes.text("window")
        if window:
            problem = f"{problem}. Preferred {window}"
        return self._close(call, sid, notes, problem, urgent, callback_line(reason), "New call")

    def _close(self, call: dict, sid: str, notes: CallNotes, problem: str, urgent: bool, speech: str, title: str) -> str:
        if self._caller is None:
            return self._end("Sorry, we cannot save that right now. Call back. Goodbye.")
        result = self._caller.capture(sid, call["from_number"], _name(notes), problem, urgent)
        lead_id = result.get("lead_id")
        outcome = "lead_saved" if lead_id else "no_details"
        self._store.update_call(sid, outcome=outcome, lead_id=lead_id, answers=notes.answers, urgent=urgent)
        if result.get("outcome") == "created":
            self._notify("Urgent call" if urgent else title, "A caller left their details", "/sales")
        return self._end(speech)

    def _save(self, sid: str, notes: CallNotes, step: int, urgent: bool) -> None:
        self._store.update_call(sid, step=step, misses=0, answers=notes.answers, urgent=urgent)


def _need(notes: CallNotes) -> str:
    for item in notes.answers:
        if item.get("step") == 0 and item.get("text") and item.get("kind") in (None, "caller"):
            return str(item["text"])
    return notes.text("service")


def _name(notes: CallNotes) -> str:
    if notes.text("name"):
        return notes.text("name")
    for item in notes.answers:
        if item.get("step") == 1 and item.get("kind") in (None, "caller"):
            return str(item.get("text") or "")
    return ""
