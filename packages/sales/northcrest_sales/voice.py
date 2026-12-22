"""The phone receptionist. SignalWire listens; this decides what to say next and saves the lead.

Spoken lines are ElevenLabs audio when that is configured, and SignalWire's Say voice otherwise.
It never records audio. It says up front that it is automated. It asks two things (what is needed, and the caller's name), saves a lead
for the number that called, and offers a live person when the office is open and a transfer number is set. A gas, smoke or flood word
sends the call straight to the transfer number at any hour. Immediate danger plays a fixed safety line first, at any step of the call.
"""

import logging
import re
from datetime import datetime, time, timezone
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from northcrest_core.pilot import PilotCapExceeded
from northcrest_core.voice_minutes import VoiceMinutes

from northcrest_sales.errors import SalesForbidden, SalesRejected
from northcrest_sales.immediate_danger import DangerReport, ImmediateDanger, company_urgent
from northcrest_sales.receptionist_speech import say_markup

log = logging.getLogger("northcrest.voice")

BASE = "/v1/webhooks/signalwire/voice"
ASK_PERSON = re.compile(r"\b(person|human|representative|operator|somebody|someone|real person|agent|receptionist)\b", re.I)
MAX_MISSES = 2
MAX_WORDS = 400
_VOICE_CAP_LINE = "This line has reached its voice minutes for the month. Try again next month."
_DANGER = ImmediateDanger()


def _response(*parts: str) -> str:
    return '<?xml version="1.0" encoding="UTF-8"?><Response>' + "".join(parts) + "</Response>"


def _gather(spoken: str, action: str = f"{BASE}/turn") -> str:
    return f'<Gather input="speech" action="{action}" method="POST" speechTimeout="auto" timeout="6" language="en-US">{spoken}</Gather>'


def is_open(now: datetime, zone: str, settings: dict) -> bool:
    local = now.astimezone(ZoneInfo(zone or "America/Los_Angeles"))
    days = {int(d) for d in str(settings.get("open_days") or "").split(",") if d.strip().isdigit()}
    start, end = settings.get("open_start") or time(8), settings.get("open_end") or time(18)
    return local.isoweekday() in days and start <= local.time().replace(tzinfo=None) < end


def is_urgent(text: str, words: str) -> bool:
    return _DANGER.found(text) or company_urgent(text, words)


def clean_number(value: str) -> str:
    digits = "".join(ch for ch in str(value or "") if ch.isdigit())
    return f"+{digits}" if digits else ""


def _clean_speech(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()[:MAX_WORDS]


class VoiceService:
    def __init__(self, store, intake, notify=None, now=None, speak=None, *, minutes=None) -> None:
        self._store = store
        self._intake = intake
        self._notify = notify or (lambda title, body, href: None)
        self._now = now or (lambda: datetime.now(timezone.utc))
        self._speak = speak or say_markup
        self._minutes = minutes
        self._voice_minutes = VoiceMinutes()

    def _line(self, text: str) -> str:
        try:
            spoken = self._speak(text)
        except Exception as exc:
            log.warning("phone receptionist speech failed (%s)", type(exc).__name__)
            return say_markup(text)
        if isinstance(spoken, str) and spoken:
            return spoken
        return say_markup(text)

    # staff ----------------------------------------------------------------------------------------

    @staticmethod
    def _office(role: str) -> None:
        if role not in {"owner", "dispatcher"}:
            raise SalesForbidden("The phone receptionist is for the owner and the dispatcher")

    def overview(self, role: str, provider_ready: bool) -> dict:
        self._office(role)
        settings = self._store.settings()
        number = self._store.texting_number()
        return {
            "provider_ready": provider_ready,
            "number": number,
            "settings": {**settings, "open_start": settings["open_start"].strftime("%H:%M"), "open_end": settings["open_end"].strftime("%H:%M")},
            "calls": [{**c, "id": str(c["id"]), "lead_id": str(c["lead_id"]) if c["lead_id"] else None} for c in self._store.recent_calls(30)],
        }

    def save_settings(self, role: str, raw: dict) -> str:
        if role != "owner":
            raise SalesForbidden("Only an owner can change the phone receptionist")
        transfer = clean_number(raw.get("transfer_number", ""))
        if raw.get("transfer_number") and len(transfer) < 11:
            raise SalesRejected("Enter the transfer number with its area code")
        days = sorted({int(d) for d in str(raw.get("open_days", "")).split(",") if d.strip().isdigit() and 1 <= int(d) <= 7})
        try:
            start, end = time.fromisoformat(str(raw.get("open_start", "08:00"))), time.fromisoformat(str(raw.get("open_end", "18:00")))
        except ValueError:
            raise SalesRejected("Enter open and close times like 08:00 and 18:00") from None
        if end <= start:
            raise SalesRejected("The office must close after it opens")
        if bool(raw.get("enabled")) and not self._store.texting_number():
            raise SalesRejected("Add your SignalWire number in Settings, Texting first. Calls come in on that same number.")
        self._store.save_settings(
            {
                "enabled": bool(raw.get("enabled")), "transfer_number": transfer, "open_start": start, "open_end": end,
                "open_days": ",".join(str(d) for d in days), "greeting": str(raw.get("greeting", "")).strip()[:300],
                "after_hours_message": str(raw.get("after_hours_message", "")).strip()[:300],
                "emergency_words": str(raw.get("emergency_words", "")).strip()[:400] or self._store.settings()["emergency_words"],
            }
        )  # fmt: skip
        return "Saved."

    # the call ---------------------------------------------------------------------------------------

    def answer(self, sid: str, caller: str, to: str) -> str:
        settings, tenant = self._store.settings(), self._store.tenant()
        if not settings["enabled"]:
            closed = f"Thanks for calling {tenant['name']}. We cannot take calls on this line right now. Try again later."
            return _response(self._line(closed), "<Hangup/>")
        if self._over_voice_cap():
            capped = f"Thanks for calling {tenant['name']}. {_VOICE_CAP_LINE}"
            return _response(self._line(capped), "<Hangup/>")
        open_now = is_open(self._now(), tenant["timezone"], settings)
        self._store.open_call(sid, clean_number(caller), clean_number(to), not open_now)
        if open_now:
            hello = settings["greeting"] or (
                f"Thanks for calling {tenant['name']}. This is the automated receptionist. "
                "I can take a message for the team, or say representative to be connected."
            )
        else:
            hello = settings["after_hours_message"] or (
                f"Thanks for calling {tenant['name']}. The office is closed right now, and this is the automated receptionist. "
                "I can take your details so the team calls you back first thing."
            )
        return _response(_gather(self._line(f"{hello} What can we help you with?")), self._no_input())

    @staticmethod
    def _no_input() -> str:
        return f'<Redirect method="POST">{BASE}/turn</Redirect>'

    def turn(self, sid: str, speech: str) -> str:
        call, settings, tenant = self._store.call(sid), self._store.settings(), self._store.tenant()
        if call is None or not settings["enabled"]:
            return _response(self._line("Sorry, we lost the connection. Call again."), "<Hangup/>")
        heard = _clean_speech(speech)
        if not heard:
            return self._miss(call, sid)
        danger = _DANGER.report(heard)
        if danger is not None:
            return self._danger_turn(call, settings, tenant, sid, heard, danger)
        return self._script_turn(call, settings, tenant, sid, heard)

    def _script_turn(self, call: dict, settings: dict, tenant: dict, sid: str, heard: str) -> str:
        answers = list(call["answers"])
        heard_urgent = is_urgent(heard, settings["emergency_words"])
        urgent = bool(call["urgent"]) or heard_urgent
        can_connect = bool(settings["transfer_number"]) and (not call["after_hours"] or urgent)
        wants_person = call["step"] == 0 and ASK_PERSON.search(heard) is not None
        if call["step"] == 0 and (wants_person or heard_urgent) and can_connect:
            return self._transfer(sid, settings, urgent, answers, heard)
        if call["step"] == 0 and wants_person:
            self._store.update_call(sid, step=0, misses=0)
            prompt = "Nobody can take the call right now, but I can pass on a message. What can we help you with?"
            return _response(_gather(self._line(prompt)), self._no_input())
        answers.append({"step": call["step"], "text": heard})
        if call["step"] == 0:
            self._store.update_call(sid, step=1, misses=0, answers=answers, urgent=urgent)
            return _response(_gather(self._line("Thanks. And what is your name?")), self._no_input())
        held = {**call, "urgent": urgent}
        return self._finish(held, sid, answers, tenant["name"])

    def _danger_turn(self, call: dict, settings: dict, tenant: dict, sid: str, heard: str, danger: DangerReport) -> str:
        answers = [*list(call["answers"]), {"step": call["step"], "text": heard}]
        self._hold_danger(call, sid, answers)
        safety = self._line(danger.line)
        if settings["transfer_number"]:
            return self._transfer(sid, settings, True, answers, heard, prefix=safety, already_saved=True)
        if int(call["step"]) == 0:
            self._try_update(sid, step=1, misses=0, answers=answers, urgent=True)
            return _response(safety, _gather(self._line("Thanks. And what is your name?")), self._no_input())
        held = {**call, "urgent": True}
        return self._finish(held, sid, self._without_danger_name(answers), tenant["name"], prefix=safety)

    def _hold_danger(self, call: dict, sid: str, answers: list) -> None:
        self._try_update(sid, urgent=True, answers=answers)
        self._save_urgent_lead({**call, "urgent": True, "answers": answers}, sid, answers)
        if not self._lead_saved(sid):
            self._safe_notify("Urgent call", "A caller reported immediate danger", "/sales")

    def _save_urgent_lead(self, call: dict, sid: str, answers: list) -> None:
        danger_text = next((a["text"] for a in answers if _DANGER.found(str(a.get("text") or ""))), "")
        need = danger_text or next((a["text"] for a in answers if a.get("step") == 0), "")
        problem = "URGENT: " + (need or "Called, reported immediate danger")
        try:
            result = self._intake.ingest(None, "phone", {"name": "", "phone": call["from_number"], "problem": problem}, "Phone call", external_id=f"call:{sid}")
        except Exception as exc:
            log.warning("phone receptionist could not save an urgent lead (%s)", type(exc).__name__)
            return
        if result.get("lead_id"):
            self._try_update(sid, lead_id=result["lead_id"], outcome="lead_saved", urgent=True, answers=answers)
            if result.get("outcome") == "created":
                self._safe_notify("Urgent call", "A caller reported immediate danger", "/sales")

    def _lead_saved(self, sid: str) -> bool:
        try:
            call = self._store.call(sid)
        except Exception as exc:
            log.warning("phone receptionist could not read the call (%s)", type(exc).__name__)
            return False
        return bool(call and call.get("lead_id"))

    def _miss(self, call: dict, sid: str) -> str:
        misses = int(call["misses"]) + 1
        if misses > MAX_MISSES:
            return self._finish(call, sid, list(call["answers"]), "", gave_up=True)
        self._store.update_call(sid, misses=misses)
        prompt = "Sorry, I did not catch that. What can we help you with?" if call["step"] == 0 else "Sorry, I did not catch that. What is your name?"
        return _response(_gather(self._line(prompt)), self._no_input())

    def _transfer(self, sid: str, settings: dict, urgent: bool, answers: list, heard: str, prefix: str = "", already_saved: bool = False) -> str:
        saved = answers if already_saved else [*answers, {"step": 0, "text": heard}]
        self._try_update(sid, outcome="transferred", urgent=urgent, answers=saved)
        if urgent and not already_saved:
            self._safe_notify("Urgent call", "A caller reported an emergency and was connected", "/sales")
        lead_in = "That sounds urgent. Connecting you now." if urgent else "One moment while I connect you."
        dial = f'<Dial timeout="20" action="{BASE}/dial" method="POST">{escape(settings["transfer_number"])}</Dial>'
        spoken = [prefix] if prefix else []
        spoken.extend([self._line(lead_in), dial])
        return _response(*spoken)

    def dial_result(self, sid: str, status: str) -> str:
        if status in ("completed", "answered"):
            return _response("<Hangup/>")
        call = self._store.call(sid)
        if call is None:
            return _response("<Hangup/>")
        self._store.update_call(sid, outcome="started", step=0, misses=0)
        prompt = "Sorry, nobody could pick up. I can take a message instead. What can we help you with?"
        if call.get("urgent"):
            prompt = "Sorry, nobody could pick up. I can still take your details. What can we help you with?"
        return _response(_gather(self._line(prompt)), self._no_input())

    def _finish(self, call: dict, sid: str, answers: list, company: str, gave_up: bool = False, prefix: str = "") -> str:
        need = next((a["text"] for a in answers if a.get("step") == 0), "")
        name = next((a["text"] for a in answers if a.get("step") == 1), "")
        if gave_up and not need and not name:
            self._try_update(sid, outcome="no_details")
            goodbye = "Sorry, I could not hear you. Call back or text this number. Goodbye."
            return _response(*([prefix] if prefix else []), self._line(goodbye), "<Hangup/>")
        self._save_finished_lead(call, sid, answers, name, need)
        thanks = "Thank you. I have your details and the team will call you back soon. Goodbye."
        parts = [prefix] if prefix else []
        parts.extend([self._line(thanks), "<Hangup/>"])
        return _response(*parts)

    def _save_finished_lead(self, call: dict, sid: str, answers: list, name: str, need: str) -> None:
        problem = ("URGENT: " if call["urgent"] else "") + (need or "Called, left no details")
        try:
            result = self._intake.ingest(
                None, "phone", {"name": name, "phone": call["from_number"], "problem": problem}, "Phone call", external_id=f"call:{sid}"
            )
        except Exception as exc:
            log.warning("phone receptionist could not save the lead (%s)", type(exc).__name__)
            return
        self._try_update(sid, outcome="lead_saved" if result["lead_id"] else "no_details", lead_id=result["lead_id"], answers=answers, urgent=call["urgent"])
        if result["outcome"] == "duplicate" and name:
            self._remember_name(sid, name)
        if result["outcome"] == "created":
            self._safe_notify("Urgent call" if call["urgent"] else "New call", "A caller left their details", "/sales")

    def _remember_name(self, sid: str, name: str) -> None:
        remember = getattr(self._intake, "remember_caller_name", None)
        if remember is None:
            return
        try:
            remember(f"call:{sid}", name)
        except Exception as exc:
            log.warning("phone receptionist could not store the caller name (%s)", type(exc).__name__)

    def ended(self, sid: str, seconds: int) -> None:
        self._rescue_danger_lead(sid)
        span = self._store.advance_duration(sid, seconds, abandon_if_started=True)
        if span is None or self._minutes is None:
            return
        previous, current = span
        added = self._voice_minutes.billed(current) - self._voice_minutes.billed(previous)
        if added > 0:
            self._minutes.record_voice_minutes(added)

    def _rescue_danger_lead(self, sid: str) -> None:
        try:
            call = self._store.call(sid)
        except Exception as exc:
            log.warning("phone receptionist could not read the call (%s)", type(exc).__name__)
            return
        if call is None or call.get("lead_id") or not _DANGER.in_answers(list(call.get("answers") or [])):
            return
        self._save_urgent_lead({**call, "urgent": True}, sid, list(call.get("answers") or []))

    def _without_danger_name(self, answers: list) -> list:
        kept = []
        for item in answers:
            if item.get("step") == 1 and _DANGER.found(str(item.get("text") or "")):
                continue
            kept.append(item)
        return kept

    def _try_update(self, sid: str, **fields) -> None:
        try:
            self._store.update_call(sid, **fields)
        except Exception as exc:
            log.warning("phone receptionist could not update the call (%s)", type(exc).__name__)

    def _safe_notify(self, title: str, body: str, href: str) -> None:
        try:
            self._notify(title, body, href)
        except Exception as exc:
            log.warning("phone receptionist notify failed (%s)", type(exc).__name__)

    def _over_voice_cap(self) -> bool:
        if self._minutes is None:
            return False
        try:
            self._minutes.require_voice()
        except PilotCapExceeded:
            return True
        return False
