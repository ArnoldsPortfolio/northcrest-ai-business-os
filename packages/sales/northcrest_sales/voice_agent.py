"""One receptionist turn. The model may only use the F3 allow-list. Owner tools are not constructed."""

import logging
import os
import re
from dataclasses import dataclass
from datetime import datetime

from northcrest_assistant.schemas import ModelMessage, ModelRequest, ToolSpec
from northcrest_harness.errors import HarnessBlocked, HarnessRefused
from northcrest_harness.session import StaffSession
from northcrest_workflows.flows.voice import run_voice

from northcrest_sales.receptionist_speech import say_markup
from northcrest_sales.voice_booking import CallerBooking, VoiceBooking
from northcrest_sales.voice_intent import (
    CallNotes,
    booked_line,
    callback_line,
    caller_agreed,
    clean_name,
    is_open,
    plain_fact,
)
from northcrest_sales.voice_xml import gather, hangup, no_input, response

logger = logging.getLogger("northcrest.voice")

TOOL_SPECS = (
    ToolSpec(
        "snapshot",
        "Office hours and whether the office is open. No customers, invoices, or payments.",
        {"type": "object", "properties": {}, "additionalProperties": False},
    ),
    ToolSpec(
        "knowledge",
        "A basic FAQ answer for this company. It never includes prices, invoices, payments, or other customers.",
        {"type": "object", "properties": {"question": {"type": "string"}}, "required": ["question"], "additionalProperties": False},
    ),
    ToolSpec(
        "schedule_search",
        "Up to three open visit times. Speak only times this returns.",
        {"type": "object", "properties": {"service": {"type": "string"}, "preference": {"type": "string"}}, "additionalProperties": False},
    ),
    ToolSpec(
        "confirm_slot",
        "Read one offered slot back. This does not book it.",
        {"type": "object", "properties": {"slot_id": {"type": "string"}}, "required": ["slot_id"], "additionalProperties": False},
    ),
    ToolSpec(
        "book_slot",
        "Book one slot the caller picked and confirm_slot already read back. Creates this caller's visit and lead only.",
        {
            "type": "object",
            "properties": {"slot_id": {"type": "string"}, "name": {"type": "string"}, "service": {"type": "string"}},
            "required": ["slot_id", "name"],
            "additionalProperties": False,
        },
    ),
    ToolSpec(
        "capture_lead",
        "Save a callback for this caller when they do not book.",
        {"type": "object", "properties": {"name": {"type": "string"}, "need": {"type": "string"}}, "required": ["name"], "additionalProperties": False},
    ),
)
_FORBIDDEN_REPLY = re.compile(r"\b(invoice|invoices|revenue|inbox|payment|refund|balance due|customer list)\b|\$\s*\d", re.I)


class ReceptionistModelDown(Exception):
    """The model is missing, failed, or returned nothing the caller can hear."""


@dataclass
class CallerTurn:
    call: dict
    sid: str
    heard: str
    settings: dict
    tenant: dict
    urgent: bool
    now: datetime


class ReceptionistModel:
    """Maps one OpenAI reply onto the harness action shape. A failure becomes the scripted flow."""

    def __init__(self, port) -> None:
        self._port = port
        self.instructions = ""

    def next_action(self, message: str, observations: tuple[str, ...]) -> dict:
        reply = self._port.respond(
            ModelRequest(instructions=self.instructions, messages=(ModelMessage("user", _bundle(message, observations)),), tools=TOOL_SPECS, fleet={})
        )
        if reply.failed:
            raise ReceptionistModelDown("model failed")
        if reply.tool_calls:
            call = reply.tool_calls[0]
            return {"type": "tool", "name": call.name, "arguments": call.arguments}
        text = " ".join(str(reply.text or "").split())
        if not text:
            raise ReceptionistModelDown("empty reply")
        return {"type": "final", "text": text[:500]}


class ReceptionistAgent:
    def __init__(self, model: ReceptionistModel) -> None:
        self._model = model

    def speak(self, turn: CallerTurn, store, intake, booking: VoiceBooking, line=None) -> str:
        spoken = line or say_markup
        holder = {"done": False, "line": ""}
        notes = CallNotes(turn.call["answers"])
        try:
            result = run_voice(
                {"text": _transcript(notes, turn.heard)},
                StaffSession(str(turn.tenant.get("id") or ""), "caller", ""),
                self._prepared(turn),
                _tools(turn, notes, store, intake, booking, holder),
            )
        except (ReceptionistModelDown, HarnessBlocked, HarnessRefused, TimeoutError, OSError) as exc:
            logger.warning("receptionist model fell back: %s", type(exc).__name__)
            return _finished(holder, spoken)
        if holder["done"]:
            return _finished(holder, spoken)
        if result.status != "succeeded":
            return ""
        reply = " ".join(str(result.output.get("reply") or "").split())[:500]
        if not reply or _FORBIDDEN_REPLY.search(reply):
            return ""
        notes.add(step=int(turn.call["step"]), kind="caller", text=turn.heard)
        notes.add(kind="agent", text=reply)
        store.update_call(turn.sid, misses=0, answers=notes.answers)
        return response(gather(spoken(reply)), no_input())

    def _prepared(self, turn: CallerTurn) -> ReceptionistModel:
        self._model.instructions = _instructions(turn)
        return self._model


def receptionist_model_from_env() -> ReceptionistModel | None:
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        return None
    try:
        from northcrest_adapters.openai_model import OpenAIModelAdapter
        from openai import OpenAI
    except ImportError:
        return None
    configured = os.environ.get("ASSISTANT_MODEL", "gpt-6-luna").strip() or "gpt-6-luna"
    model = "gpt-4.1-mini" if configured == "gpt-6-luna" else configured
    client = OpenAI(api_key=key, timeout=8.0, max_retries=0)
    port = OpenAIModelAdapter(model=model, api_key=key, reasoning_effort="low", client=client)
    return ReceptionistModel(port)


def _tools(turn: CallerTurn, notes: CallNotes, store, intake, booking: VoiceBooking, holder: dict) -> dict:
    facts = _Office(turn)
    caller = CallerBooking(intake, booking)
    return {
        "snapshot": _Snapshot(facts),
        "knowledge": _Knowledge(facts, booking),
        "schedule_search": _Search(turn, notes, booking, store),
        "confirm_slot": _Confirm(notes, store, turn.sid),
        "book_slot": _Book(turn, notes, caller, store, holder),
        "capture_lead": _Lead(turn, notes, caller, store, holder),
    }


class _Office:
    def __init__(self, turn: CallerTurn) -> None:
        self._turn = turn

    def line(self) -> str:
        tenant, settings = self._turn.tenant, self._turn.settings
        zone = tenant.get("timezone") or "America/Los_Angeles"
        state = "open now" if is_open(self._turn.now, zone, settings) else "closed now"
        name = tenant.get("name") or "the office"
        return f"{name} is {state}. Office hours are {_clock(settings.get('open_start'))} to {_clock(settings.get('open_end'))} ({zone})."


class _Snapshot:
    def __init__(self, office: _Office) -> None:
        self._office = office

    def read(self, _arguments: dict) -> str:
        return self._office.line()


class _Knowledge:
    def __init__(self, office: _Office, booking: VoiceBooking) -> None:
        self._office = office
        self._booking = booking

    def read(self, arguments: dict) -> str:
        question = " ".join(str(arguments.get("question") or "").split())[:200]
        try:
            rows = self._booking.faq(question)
        except Exception:
            rows = []
        facts = [self._office.line(), *[plain_fact(row) for row in rows]]
        return " ".join(fact for fact in facts if fact)[:800]


class _Search:
    def __init__(self, turn: CallerTurn, notes: CallNotes, booking: VoiceBooking, store) -> None:
        self._turn = turn
        self._notes = notes
        self._booking = booking
        self._store = store

    def read(self, arguments: dict) -> str:
        service = " ".join(str(arguments.get("service") or self._notes.text("service") or self._turn.heard).split())[:200]
        preference = " ".join(str(arguments.get("preference") or self._turn.heard).split())[:200]
        zone = self._turn.tenant.get("timezone") or "America/Los_Angeles"
        slots = self._booking.search(service, preference, self._turn.settings, zone)
        self._notes.drop("offers")
        self._notes.add(kind="offers", slots=[slot.public() for slot in slots])
        self._store.update_call(self._turn.sid, answers=self._notes.answers)
        if not slots:
            return "No open slots. Call capture_lead and tell the caller the team will call back."
        listed = " ".join(f"{slot.token}: {slot.label}" for slot in slots)
        if slots[0].widened:
            return f"Nothing matched that window. Next openings: {listed}"
        return listed


class _Confirm:
    def __init__(self, notes: CallNotes, store, sid: str) -> None:
        self._notes = notes
        self._store = store
        self._sid = sid

    def read(self, arguments: dict) -> str:
        token = str(arguments.get("slot_id") or "")
        slot = self._notes.slot(token)
        if slot is None:
            return "That slot was not offered. Call schedule_search first."
        self._notes.add(kind="confirmed", token=token, text=str(slot.get("label") or ""))
        self._store.update_call(self._sid, answers=self._notes.answers)
        return f"Read back {slot.get('label')}. Book it only after the caller agrees."


class _Book:
    def __init__(self, turn: CallerTurn, notes: CallNotes, caller: CallerBooking, store, holder: dict) -> None:
        self._turn = turn
        self._notes = notes
        self._caller = caller
        self._store = store
        self._holder = holder

    def read(self, arguments: dict) -> str:
        token = str(arguments.get("slot_id") or "")
        slot = self._notes.slot(token)
        if slot is None:
            return "That slot was not offered."
        if not self._notes.confirmed(token):
            return "Call confirm_slot before booking."
        if not caller_agreed(self._turn.heard, token, self._notes.offers()):
            return "The caller has not picked that time yet."
        name = clean_name(str(arguments.get("name") or "")) or self._notes.text("name")
        if len(name) < 2:
            return "Ask for the caller's name before booking."
        service = " ".join(str(arguments.get("service") or self._notes.text("service") or "service visit").split())[:160]
        outcome = self._caller.place(self._turn.sid, self._turn.call["from_number"], name, service, slot, self._turn.urgent)
        return self._finish(outcome, name, service, slot)

    def _finish(self, outcome: dict, name: str, service: str, slot: dict) -> str:
        held = outcome.get("booking") or {}
        lead_id = (outcome.get("lead") or {}).get("lead_id")
        if not held.get("ok"):
            self._hold(callback_line("I could not lock that time."), lead_id)
            return "Booking failed. The callback is saved. Say that and stop."
        label = str(slot.get("label") or "")
        self._notes.add(kind="booked", text=label, appointment_id=held.get("appointment_id"))
        self._store.update_call(self._turn.sid, outcome="lead_saved", lead_id=lead_id, answers=self._notes.answers, urgent=self._turn.urgent)
        self._holder["done"] = True
        self._holder["line"] = booked_line(name, label, service)
        return f"Booked {slot.get('token')}."

    def _hold(self, line: str, lead_id) -> None:
        self._store.update_call(self._turn.sid, outcome="lead_saved" if lead_id else "no_details", lead_id=lead_id, answers=self._notes.answers)
        self._holder["done"] = True
        self._holder["line"] = line


class _Lead:
    def __init__(self, turn: CallerTurn, notes: CallNotes, caller: CallerBooking, store, holder: dict) -> None:
        self._turn = turn
        self._notes = notes
        self._caller = caller
        self._store = store
        self._holder = holder

    def read(self, arguments: dict) -> str:
        name = clean_name(str(arguments.get("name") or "")) or self._notes.text("name")
        if len(name) < 2:
            return "Ask for the caller's name, then call capture_lead."
        need = " ".join(str(arguments.get("need") or self._turn.heard).split())[:400]
        result = self._caller.capture(self._turn.sid, self._turn.call["from_number"], name, need, self._turn.urgent)
        lead_id = result.get("lead_id")
        self._store.update_call(
            self._turn.sid, outcome="lead_saved" if lead_id else "no_details", lead_id=lead_id, answers=self._notes.answers, urgent=self._turn.urgent
        )
        self._holder["done"] = True
        self._holder["line"] = "Thank you. I have your details and the team will call you back soon. Goodbye."
        return "Lead saved."


def _instructions(turn: CallerTurn) -> str:
    name = turn.tenant.get("name") or "the company"
    return (
        f"You are the automated phone receptionist for {name}. You are not the owner's assistant. "
        "You may answer a basic question with snapshot or knowledge, search open visit times, read one time back, "
        "book a time the caller already picked, or save a callback lead. "
        "Never quote a price, take a payment, list customers, open an inbox, or mention invoices or revenue. "
        "Never say a time schedule_search did not return. Ask for the caller's name before booking or saving a lead. "
        "Speak one or two short sentences."
    )


def _bundle(message: str, observations: tuple[str, ...]) -> str:
    if not observations:
        return message
    prior = "\n".join(f"Tool: {item}" for item in observations)
    return f"{message}\n{prior}"


def _transcript(notes: CallNotes, heard: str) -> str:
    lines = []
    for item in notes.answers[-8:]:
        text = str(item.get("text") or "")
        if item.get("kind") == "agent" and text:
            lines.append(f"Receptionist: {text}")
        elif item.get("kind") == "caller" and text:
            lines.append(f"Caller: {text}")
    lines.append(f"Caller: {heard}")
    return "\n".join(lines)[:1500]


def _finished(holder: dict, line) -> str:
    if not holder.get("done"):
        return ""
    return hangup(line(str(holder.get("line") or "Thank you. Goodbye.")))


def _clock(value) -> str:
    if hasattr(value, "strftime"):
        return value.strftime("%H:%M")
    return str(value or "")
