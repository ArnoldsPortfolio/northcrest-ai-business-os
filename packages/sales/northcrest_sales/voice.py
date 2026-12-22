"""The phone receptionist. A deterministic shell runs first. A scoped model may speak only after that.

Spoken lines go through `_line`: ElevenLabs audio when that is configured, and SignalWire's Say voice otherwise.
The shell checks the dialed company, office hours, emergency words, the monthly voice-minute cap, and a request
for a person before any model call. The model may search slots, read one back, book it, or save a lead. It cannot
see revenue, invoices, payments, the customer list, or the inbox. If the model is missing or fails, the script
books a visit or saves a callback. Audio is never recorded.
"""

import logging
import re
from datetime import datetime, time, timezone
from xml.sax.saxutils import escape

from northcrest_core.pilot import PilotCapExceeded
from northcrest_core.voice_minutes import VoiceMinutes

from northcrest_sales.errors import SalesForbidden, SalesRejected
from northcrest_sales.receptionist_speech import say_markup
from northcrest_sales.voice_agent import CallerTurn, ReceptionistAgent
from northcrest_sales.voice_intent import caller_turns, is_open, is_urgent, wants_person
from northcrest_sales.voice_script import ScriptedReceptionist
from northcrest_sales.voice_xml import BASE, gather, hangup, lost, no_input, response

logger = logging.getLogger("northcrest.voice")

MAX_MISSES = 2
MAX_TURNS = 12
MAX_WORDS = 400
_VOICE_CAP_LINE = "This line has reached its voice minutes for the month. Try again next month."

__all__ = ["VoiceService", "clean_number", "is_open", "is_urgent"]


def clean_number(value: str) -> str:
    digits = "".join(character for character in str(value or "") if character.isdigit())
    return f"+{digits}" if digits else ""


def _clean_speech(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()[:MAX_WORDS]


class VoiceService:
    def __init__(
        self,
        store,
        intake,
        notify=None,
        now=None,
        speak=None,
        booking=None,
        agent: ReceptionistAgent | None = None,
        *,
        minutes=None,
    ) -> None:
        self._store = store
        self._intake = intake
        self._notify = notify or (lambda title, body, href: None)
        self._now = now or (lambda: datetime.now(timezone.utc))
        self._speak = speak or say_markup
        self._minutes = minutes
        self._voice_minutes = VoiceMinutes()
        self._booking = booking
        self._agent = agent
        self._script = ScriptedReceptionist(store, intake, self._notify, booking, self._now, self._line)

    def _line(self, text: str) -> str:
        try:
            spoken = self._speak(text)
        except Exception as exc:
            logger.warning("phone receptionist speech failed (%s)", type(exc).__name__)
            return say_markup(text)
        if isinstance(spoken, str) and spoken:
            return spoken
        return say_markup(text)

    @staticmethod
    def _office(role: str) -> None:
        if role not in {"owner", "dispatcher"}:
            raise SalesForbidden("The phone receptionist is for the owner and the dispatcher")

    def overview(self, role: str, provider_ready: bool) -> dict:
        self._office(role)
        settings = self._store.settings()
        number = self._store.texting_number()
        calls = [{**call, "id": str(call["id"]), "lead_id": str(call["lead_id"]) if call["lead_id"] else None} for call in self._store.recent_calls(30)]
        saved = {**settings, "open_start": settings["open_start"].strftime("%H:%M"), "open_end": settings["open_end"].strftime("%H:%M")}
        return {"provider_ready": provider_ready, "number": number, "settings": saved, "calls": calls}

    def save_settings(self, role: str, raw: dict) -> str:
        if role != "owner":
            raise SalesForbidden("Only an owner can change the phone receptionist")
        transfer = clean_number(raw.get("transfer_number", ""))
        if raw.get("transfer_number") and len(transfer) < 11:
            raise SalesRejected("Enter the transfer number with its area code")
        days = sorted({int(day) for day in str(raw.get("open_days", "")).split(",") if day.strip().isdigit() and 1 <= int(day) <= 7})
        start, end = _hours(raw)
        if bool(raw.get("enabled")) and not self._store.texting_number():
            raise SalesRejected("Add your SignalWire number in Settings, Texting first. Calls come in on that same number.")
        self._store.save_settings(_settings_row(raw, transfer, start, end, days, self._store.settings()["emergency_words"]))
        return "Saved."

    def answer(self, sid: str, caller: str, to: str) -> str:
        settings, tenant = self._store.settings(), self._store.tenant()
        if not settings["enabled"]:
            closed = f"Thanks for calling {tenant['name']}. We cannot take calls on this line right now. Try again later."
            return hangup(self._line(closed))
        if self._over_voice_cap():
            capped = f"Thanks for calling {tenant['name']}. {_VOICE_CAP_LINE}"
            return hangup(self._line(capped))
        open_now = is_open(self._now(), tenant["timezone"], settings)
        self._store.open_call(sid, clean_number(caller), clean_number(to), not open_now)
        hello = _greeting(settings, tenant["name"], open_now)
        return response(gather(self._line(f"{hello} What can we help you with?")), no_input())

    def turn(self, sid: str, speech: str) -> str:
        loaded = self._loaded(sid)
        if loaded is None:
            return lost()
        call, settings, tenant = loaded
        if call["outcome"] != "started":
            return hangup(self._line("This call is already finished. Goodbye."))
        heard = _clean_speech(speech)
        if not heard:
            return self._miss(call, sid)
        if caller_turns(call["answers"]) >= MAX_TURNS:
            return self._script.give_up(call, sid)
        urgent = bool(call["urgent"]) or is_urgent(heard, settings["emergency_words"])
        action = _shell_action(call, heard, settings, urgent)
        if action == "transfer":
            return self._transfer(sid, settings, urgent, list(call["answers"]), heard)
        if action == "message":
            self._store.update_call(sid, step=0, misses=0)
            prompt = "Nobody can take the call right now, but I can pass on a message. What can we help you with?"
            return response(gather(self._line(prompt)), no_input())
        return self._converse(call, sid, heard, settings, tenant, urgent)

    def dial_result(self, sid: str, status: str) -> str:
        if status in ("completed", "answered"):
            return response("<Hangup/>")
        call = self._store.call(sid)
        if call is None:
            return response("<Hangup/>")
        self._store.update_call(sid, outcome="started", step=0, misses=0)
        prompt = "Sorry, nobody could pick up. I can take a message instead. What can we help you with?"
        return response(gather(self._line(prompt)), no_input())

    def ended(self, sid: str, seconds: int) -> None:
        span = self._store.advance_duration(sid, seconds, abandon_if_started=True)
        if span is None or self._minutes is None:
            return
        previous, current = span
        added = self._voice_minutes.billed(current) - self._voice_minutes.billed(previous)
        if added > 0:
            self._minutes.record_voice_minutes(added)

    def _over_voice_cap(self) -> bool:
        if self._minutes is None:
            return False
        try:
            self._minutes.require_voice()
        except PilotCapExceeded:
            return True
        return False

    def _loaded(self, sid: str):
        call, settings = self._store.call(sid), self._store.settings()
        if call is None or not settings["enabled"]:
            return None
        return call, settings, self._store.tenant()

    def _converse(self, call: dict, sid: str, heard: str, settings: dict, tenant: dict, urgent: bool) -> str:
        spoken = self._agent_speak(call, sid, heard, settings, tenant, urgent)
        if spoken:
            return spoken
        try:
            return self._script.turn(call, sid, heard, settings, tenant, urgent)
        except Exception as exc:
            logger.warning("receptionist script failed: %s", type(exc).__name__)
            return hangup(self._line("Sorry, something went wrong. Call back or text this number. Goodbye."))

    def _agent_speak(self, call: dict, sid: str, heard: str, settings: dict, tenant: dict, urgent: bool) -> str:
        if self._agent is None or self._booking is None:
            return ""
        turn = CallerTurn(call, sid, heard, settings, tenant, urgent, self._now())
        try:
            return self._agent.speak(turn, self._store, self._intake, self._booking, self._line)
        except Exception as exc:
            logger.warning("receptionist model fell back: %s", type(exc).__name__)
            return ""

    def _miss(self, call: dict, sid: str) -> str:
        misses = int(call["misses"]) + 1
        if misses > MAX_MISSES:
            return self._script.give_up(call, sid)
        self._store.update_call(sid, misses=misses)
        return response(gather(self._line(self._script.miss_prompt(int(call["step"])))), no_input())

    def _transfer(self, sid: str, settings: dict, urgent: bool, answers: list, heard: str) -> str:
        self._store.update_call(sid, outcome="transferred", urgent=urgent, answers=[*answers, {"step": 0, "kind": "caller", "text": heard}])
        if urgent:
            self._notify("Urgent call", "A caller reported an emergency and was connected", "/sales")
        lead_in = "That sounds urgent. Connecting you now." if urgent else "One moment while I connect you."
        number = escape(settings["transfer_number"])
        return response(self._line(lead_in), f'<Dial timeout="20" action="{BASE}/dial" method="POST">{number}</Dial>')


def _shell_action(call: dict, heard: str, settings: dict, urgent: bool) -> str:
    person = wants_person(heard)
    if not person and not urgent:
        return ""
    if settings.get("transfer_number") and (urgent or not call["after_hours"]):
        return "transfer"
    if person and int(call["step"]) == 0:
        return "message"
    return ""


def _greeting(settings: dict, company: str, open_now: bool) -> str:
    if open_now:
        return settings["greeting"] or (
            f"Thanks for calling {company}. This is the automated receptionist. "
            "I can book a visit, take a message for the team, or say representative to be connected."
        )
    return settings["after_hours_message"] or (
        f"Thanks for calling {company}. The office is closed right now, and this is the automated receptionist. "
        "I can book a later visit, or take your details so the team calls you back first thing."
    )


def _hours(raw: dict) -> tuple[time, time]:
    try:
        start = time.fromisoformat(str(raw.get("open_start", "08:00")))
        end = time.fromisoformat(str(raw.get("open_end", "18:00")))
    except ValueError:
        raise SalesRejected("Enter open and close times like 08:00 and 18:00") from None
    if end <= start:
        raise SalesRejected("The office must close after it opens")
    return start, end


def _settings_row(raw: dict, transfer: str, start: time, end: time, days: list[int], emergency: str) -> dict:
    return {
        "enabled": bool(raw.get("enabled")),
        "transfer_number": transfer,
        "open_start": start,
        "open_end": end,
        "open_days": ",".join(str(day) for day in days),
        "greeting": str(raw.get("greeting", "")).strip()[:300],
        "after_hours_message": str(raw.get("after_hours_message", "")).strip()[:300],
        "emergency_words": str(raw.get("emergency_words", "")).strip()[:400] or emergency,
    }
