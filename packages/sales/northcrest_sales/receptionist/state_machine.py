"""Code-owned call states. The model never chooses the next state."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class CallState(str, Enum):
    GREET = "GREET"
    UNDERSTAND = "UNDERSTAND"
    TRIAGE = "TRIAGE"
    COLLECT = "COLLECT"
    OFFER_TIMES = "OFFER_TIMES"
    CONFIRM = "CONFIRM"
    CLOSE = "CLOSE"
    TRANSFER = "TRANSFER"
    EMERGENCY = "EMERGENCY"


class CallEvent(str, Enum):
    CALLER_SPOKE = "caller_spoke"
    SERVICE_ISSUE = "service_issue"
    FAQ_DONE = "faq_done"
    IN_AREA = "in_area"
    OUT_OF_AREA = "out_of_area"
    WANTS_BOOKING = "wants_booking"
    CALLBACK_ONLY = "callback_only"
    SLOT_SELECTED = "slot_selected"
    NO_SLOTS = "no_slots"
    CONFIRMED = "confirmed"
    SLOT_TAKEN = "slot_taken"
    TRANSFER_ANSWERED = "transfer_answered"
    TRANSFER_FAILED = "transfer_failed"
    SAFETY_DONE = "safety_done"
    HANGUP = "hangup"
    EMERGENCY = "emergency"
    TRANSFER = "transfer"
    MISUNDERSTOOD = "misunderstood"


@dataclass(frozen=True)
class StateSpec:
    state: CallState
    goal: str
    required_slots: tuple[str, ...]
    allowed_tools: tuple[str, ...]
    exits: tuple[str, ...]
    instructions: str


_STYLE = (
    "Speak 1 or 2 short sentences. Ask one question at a time. "
    "No lists, no markdown, no filler. Do not invent a price, an arrival time, or a booking. "
    "If asked whether you are a person, say plainly that you are an AI assistant."
)

SPECS: dict[CallState, StateSpec] = {
    CallState.GREET: StateSpec(
        state=CallState.GREET,
        goal="Deliver the AI and recording disclosure, greet, and ask how to help.",
        required_slots=(),
        allowed_tools=(),
        exits=("caller_spoke -> UNDERSTAND", "emergency -> EMERGENCY", "transfer -> TRANSFER"),
        instructions=(f"You just greeted the caller. Wait for them to say why they called. {_STYLE}"),
    ),
    CallState.UNDERSTAND: StateSpec(
        state=CallState.UNDERSTAND,
        goal="Identify intent and trade.",
        required_slots=("problem_summary", "trade"),
        allowed_tools=("transfer_to_human",),
        exits=(
            "service issue -> TRIAGE",
            "FAQ answered and done -> CLOSE",
            "out of scope or 2 misses -> TRANSFER",
            "emergency -> EMERGENCY",
        ),
        instructions=(f"Find out what the caller needs and which trade it is. If they need a person, call transfer_to_human. {_STYLE}"),
    ),
    CallState.TRIAGE: StateSpec(
        state=CallState.TRIAGE,
        goal="Acknowledge the issue, ask dispatcher questions, check urgency and service area.",
        required_slots=("problem_summary", "urgency", "zip_or_area"),
        allowed_tools=("transfer_to_human",),
        exits=("in area -> COLLECT", "out of area -> CLOSE", "safety cue -> EMERGENCY"),
        instructions=(
            f"Acknowledge the problem, then ask one trade-specific dispatcher question. Collect urgency and the ZIP or area. Never diagnose. {_STYLE}"
        ),
    ),
    CallState.COLLECT: StateSpec(
        state=CallState.COLLECT,
        goal="Gather missing caller details in any order. Never re-ask a filled slot.",
        required_slots=("caller_name", "callback_phone", "street_address"),
        allowed_tools=("transfer_to_human", "take_message"),
        exits=(
            "all required slots filled and wants booking -> OFFER_TIMES",
            "callback only -> CONFIRM",
            "corrected ZIP out of area -> CLOSE",
            "emergency -> EMERGENCY",
            "transfer -> TRANSFER",
        ),
        instructions=(
            "Collect only the missing name, callback number, or street address. "
            "Accept any of those in any order. Do not re-ask a detail already given. "
            f"{_STYLE}"
        ),
    ),
    CallState.OFFER_TIMES: StateSpec(
        state=CallState.OFFER_TIMES,
        goal="Offer real open times from get_availability.",
        required_slots=("selected_slot_id",),
        allowed_tools=("get_availability", "transfer_to_human"),
        exits=("valid slot_id -> CONFIRM", "no slots fit -> CONFIRM", "corrected ZIP out of area -> CLOSE"),
        instructions=(
            "If the caller gave no day, call get_availability for the soonest openings. "
            f"Offer at most two slots the tool returned. Do not invent a time. {_STYLE}"
        ),
    ),
    CallState.CONFIRM: StateSpec(
        state=CallState.CONFIRM,
        goal="Read back name, phone, address, and time once. Commit only after the caller confirms.",
        required_slots=("caller_confirmed",),
        allowed_tools=("book_appointment", "take_message", "transfer_to_human"),
        exits=(
            "tool confirmed -> CLOSE",
            "slot taken -> OFFER_TIMES",
            "wants booking before times were offered -> OFFER_TIMES",
            "corrected ZIP out of area -> CLOSE",
        ),
        instructions=(
            "Read back the collected details once. If they correct one field, change only that field. "
            "Call take_message or book_appointment only after they confirm. "
            "Never say booked until the tool confirms it. "
            f"{_STYLE}"
        ),
    ),
    CallState.CLOSE: StateSpec(
        state=CallState.CLOSE,
        goal="Give the next step, say goodbye, and end the call.",
        required_slots=(),
        allowed_tools=(),
        exits=("hangup -> post-call work",),
        instructions=f"Give one clear next step and a short goodbye. {_STYLE}",
    ),
    CallState.TRANSFER: StateSpec(
        state=CallState.TRANSFER,
        goal="Hand the caller to a person, or take an urgent callback if nobody answers.",
        required_slots=(),
        allowed_tools=("transfer_to_human", "take_message"),
        exits=("answered -> CLOSE", "unanswered or no number -> capture callback -> CLOSE"),
        instructions=(f"Tell the caller you are connecting them. If nobody answers, take a callback message. {_STYLE}"),
    ),
    CallState.EMERGENCY: StateSpec(
        state=CallState.EMERGENCY,
        goal="Tell the caller to get safe and call 911 or the utility, then alert the on-call human.",
        required_slots=(),
        allowed_tools=(),
        exits=("always speak the safety line first", "then transfer or alert and close"),
        instructions=(f"This is an emergency. Tell the caller to get to safety and call 911 or the utility. Do not collect booking details. {_STYLE}"),
    ),
}

_FORWARD: dict[tuple[CallState, CallEvent], CallState] = {
    (CallState.GREET, CallEvent.CALLER_SPOKE): CallState.UNDERSTAND,
    (CallState.UNDERSTAND, CallEvent.SERVICE_ISSUE): CallState.TRIAGE,
    (CallState.UNDERSTAND, CallEvent.FAQ_DONE): CallState.CLOSE,
    (CallState.TRIAGE, CallEvent.IN_AREA): CallState.COLLECT,
    (CallState.TRIAGE, CallEvent.OUT_OF_AREA): CallState.CLOSE,
    (CallState.COLLECT, CallEvent.OUT_OF_AREA): CallState.CLOSE,
    (CallState.OFFER_TIMES, CallEvent.OUT_OF_AREA): CallState.CLOSE,
    (CallState.CONFIRM, CallEvent.OUT_OF_AREA): CallState.CLOSE,
    (CallState.COLLECT, CallEvent.CALLBACK_ONLY): CallState.CONFIRM,
    (CallState.OFFER_TIMES, CallEvent.CALLBACK_ONLY): CallState.CONFIRM,
    (CallState.OFFER_TIMES, CallEvent.SLOT_SELECTED): CallState.CONFIRM,
    (CallState.OFFER_TIMES, CallEvent.NO_SLOTS): CallState.CONFIRM,
    (CallState.CONFIRM, CallEvent.CONFIRMED): CallState.CLOSE,
    (CallState.CONFIRM, CallEvent.SLOT_TAKEN): CallState.OFFER_TIMES,
    (CallState.TRANSFER, CallEvent.TRANSFER_ANSWERED): CallState.CLOSE,
    (CallState.TRANSFER, CallEvent.TRANSFER_FAILED): CallState.CLOSE,
    (CallState.EMERGENCY, CallEvent.SAFETY_DONE): CallState.TRANSFER,
    (CallState.CLOSE, CallEvent.IN_AREA): CallState.COLLECT,
    (CallState.CLOSE, CallEvent.HANGUP): CallState.CLOSE,
}

MAX_MISSES = 2


class IllegalTransition(ValueError):
    """The requested event is not an exit from the current state."""


class CallStateMachine:
    """Deterministic transitions. Emergency and transfer override every state."""

    def __init__(self, *, booking_enabled: bool = False) -> None:
        self._state = CallState.GREET
        self._booking_enabled = booking_enabled
        self._misses = 0

    @property
    def state(self) -> CallState:
        return self._state

    @property
    def misses(self) -> int:
        return self._misses

    def spec(self) -> StateSpec:
        return SPECS[self._state]

    def apply(self, event: CallEvent | str) -> CallState:
        chosen = event if isinstance(event, CallEvent) else CallEvent(event)
        if chosen is CallEvent.EMERGENCY:
            self._state = CallState.EMERGENCY
            return self._state
        if chosen is CallEvent.TRANSFER:
            self._state = CallState.TRANSFER
            return self._state
        if chosen is CallEvent.HANGUP:
            self._state = CallState.CLOSE
            return self._state
        if chosen is CallEvent.MISUNDERSTOOD:
            return self._miss()
        return self._forward(chosen)

    def _miss(self) -> CallState:
        self._misses += 1
        if self._misses >= MAX_MISSES:
            self._state = CallState.TRANSFER
        return self._state

    def _forward(self, event: CallEvent) -> CallState:
        if event is CallEvent.WANTS_BOOKING:
            return self._booking_exit()
        nxt = _FORWARD.get((self._state, event))
        if nxt is None:
            raise IllegalTransition(f"{self._state.value} cannot take {event.value}")
        if event is not CallEvent.MISUNDERSTOOD:
            self._misses = 0
        self._state = nxt
        return self._state

    def _booking_exit(self) -> CallState:
        if self._state is CallState.CONFIRM and self._booking_enabled:
            self._misses = 0
            self._state = CallState.OFFER_TIMES
            return self._state
        if self._state is not CallState.COLLECT:
            raise IllegalTransition(f"{self._state.value} cannot take wants_booking")
        self._misses = 0
        self._state = CallState.OFFER_TIMES if self._booking_enabled else CallState.CONFIRM
        return self._state
