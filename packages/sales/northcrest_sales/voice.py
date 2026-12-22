"""The phone receptionist. SignalWire does the listening and speaking; this decides what to say next and saves the lead.

It never records audio. It says up front that it is automated. It asks two things (what is needed, and the caller's name), saves a lead
for the number that called, and offers a live person when the office is open and a transfer number is set. A gas, smoke or flood word
sends the call straight to the transfer number at any hour.
"""

import logging
import re
from datetime import datetime, time, timezone
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from northcrest_sales.errors import SalesForbidden, SalesRejected
from northcrest_sales.streaming.gate import connect_response

logger = logging.getLogger(__name__)

BASE = "/v1/webhooks/signalwire/voice"
VOICE = "Polly.Joanna"
ASK_PERSON = re.compile(r"\b(person|human|representative|operator|somebody|someone|real person|agent|receptionist)\b", re.I)
MAX_MISSES = 2
MAX_WORDS = 400


def _say(text: str) -> str:
    return f'<Say voice="{VOICE}">{escape(text)}</Say>'


def _response(*parts: str) -> str:
    return '<?xml version="1.0" encoding="UTF-8"?><Response>' + "".join(parts) + "</Response>"


def _gather(prompt: str, action: str = f"{BASE}/turn") -> str:
    return f'<Gather input="speech" action="{action}" method="POST" speechTimeout="auto" timeout="6" language="en-US">{_say(prompt)}</Gather>'


def continue_with_gather(prompt: str) -> str:
    """The scripted receptionist, used when the live stream cannot start."""
    return _response(_gather(prompt), f'<Redirect method="POST">{BASE}/turn</Redirect>')


def _streamed_answer(sid: str, tenant_id: str, caller: str, dialed: str, after_hours: bool) -> str:
    try:
        return connect_response(sid, tenant_id, caller, dialed, after_hours)
    except Exception:  # noqa: BLE001 — a setup bug must fall back to the script, not drop the call
        logger.exception("voice stream setup failed")
        return ""


def is_open(now: datetime, zone: str, settings: dict) -> bool:
    local = now.astimezone(ZoneInfo(zone or "America/Los_Angeles"))
    days = {int(d) for d in str(settings.get("open_days") or "").split(",") if d.strip().isdigit()}
    start, end = settings.get("open_start") or time(8), settings.get("open_end") or time(18)
    return local.isoweekday() in days and start <= local.time().replace(tzinfo=None) < end


def is_urgent(text: str, words: str) -> bool:
    low = text.lower()
    return any(word.strip() and word.strip().lower() in low for word in words.split(","))


def clean_number(value: str) -> str:
    digits = "".join(ch for ch in str(value or "") if ch.isdigit())
    return f"+{digits}" if digits else ""


def _clean_speech(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()[:MAX_WORDS]


class VoiceService:
    def __init__(self, store, intake, notify=None, now=None) -> None:
        self._store = store
        self._intake = intake
        self._notify = notify or (lambda title, body, href: None)
        self._now = now or (lambda: datetime.now(timezone.utc))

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
            return _response(_say(f"Thanks for calling {tenant['name']}. We cannot take calls on this line right now. Try again later."), "<Hangup/>")
        open_now = is_open(self._now(), tenant["timezone"], settings)
        caller_number, dialed = clean_number(caller), clean_number(to)
        self._store.open_call(sid, caller_number, dialed, not open_now)
        streamed = _streamed_answer(sid, str(tenant.get("id") or ""), caller_number, dialed, not open_now)
        if streamed:
            return streamed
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
        return _response(_gather(f"{hello} What can we help you with?"), self._no_input())

    @staticmethod
    def _no_input() -> str:
        return f'<Redirect method="POST">{BASE}/turn</Redirect>'

    def turn(self, sid: str, speech: str) -> str:
        call, settings, tenant = self._store.call(sid), self._store.settings(), self._store.tenant()
        if call is None or not settings["enabled"]:
            return _response(_say("Sorry, we lost the connection. Call again."), "<Hangup/>")
        heard = _clean_speech(speech)
        if not heard:
            return self._miss(call, sid)
        answers = list(call["answers"])
        urgent = bool(call["urgent"]) or (call["step"] == 0 and is_urgent(heard, settings["emergency_words"]))
        can_connect = bool(settings["transfer_number"]) and (not call["after_hours"] or urgent)
        wants_person = call["step"] == 0 and ASK_PERSON.search(heard) is not None
        if call["step"] == 0 and (wants_person or urgent) and can_connect:
            return self._transfer(sid, settings, urgent, answers, heard)
        if call["step"] == 0 and wants_person:
            self._store.update_call(sid, step=0, misses=0)
            return _response(_gather("Nobody can take the call right now, but I can pass on a message. What can we help you with?"), self._no_input())
        answers.append({"step": call["step"], "text": heard})
        if call["step"] == 0:
            self._store.update_call(sid, step=1, misses=0, answers=answers, urgent=urgent)
            return _response(_gather("Thanks. And what is your name?"), self._no_input())
        return self._finish(call, sid, answers, tenant["name"])

    def _miss(self, call: dict, sid: str) -> str:
        misses = int(call["misses"]) + 1
        if misses > MAX_MISSES:
            return self._finish(call, sid, list(call["answers"]), "", gave_up=True)
        self._store.update_call(sid, misses=misses)
        prompt = "Sorry, I did not catch that. What can we help you with?" if call["step"] == 0 else "Sorry, I did not catch that. What is your name?"
        return _response(_gather(prompt), self._no_input())

    def _transfer(self, sid: str, settings: dict, urgent: bool, answers: list, heard: str) -> str:
        self._store.update_call(sid, outcome="transferred", urgent=urgent, answers=[*answers, {"step": 0, "text": heard}])
        if urgent:
            self._notify("Urgent call", "A caller reported an emergency and was connected", "/sales")
        lead_in = "That sounds urgent. Connecting you now." if urgent else "One moment while I connect you."
        return _response(_say(lead_in), f'<Dial timeout="20" action="{BASE}/dial" method="POST">{escape(settings["transfer_number"])}</Dial>')

    def dial_result(self, sid: str, status: str) -> str:
        if status in ("completed", "answered"):
            return _response("<Hangup/>")
        call = self._store.call(sid)
        if call is None:
            return _response("<Hangup/>")
        self._store.update_call(sid, outcome="started", step=0, misses=0)
        return _response(_gather("Sorry, nobody could pick up. I can take a message instead. What can we help you with?"), self._no_input())

    def _finish(self, call: dict, sid: str, answers: list, company: str, gave_up: bool = False) -> str:
        need = next((a["text"] for a in answers if a["step"] == 0), "")
        name = next((a["text"] for a in answers if a["step"] == 1), "")
        if gave_up and not need and not name:
            self._store.update_call(sid, outcome="no_details")
            return _response(_say("Sorry, I could not hear you. Call back or text this number. Goodbye."), "<Hangup/>")
        problem = ("URGENT: " if call["urgent"] else "") + (need or "Called, left no details")
        result = self._intake.ingest(None, "phone", {"name": name, "phone": call["from_number"], "problem": problem}, "Phone call", external_id=f"call:{sid}")
        self._store.update_call(sid, outcome="lead_saved" if result["lead_id"] else "no_details", lead_id=result["lead_id"], answers=answers)
        if result["outcome"] == "created":
            self._notify("Urgent call" if call["urgent"] else "New call", "A caller left their details", "/sales")
        return _response(_say("Thank you. I have your details and the team will call you back soon. Goodbye."), "<Hangup/>")

    def ended(self, sid: str, seconds: int) -> None:
        call = self._store.call(sid)
        if call is None:
            return
        self._store.update_call(sid, duration_seconds=seconds, **({"outcome": "abandoned"} if call["outcome"] == "started" else {}))
