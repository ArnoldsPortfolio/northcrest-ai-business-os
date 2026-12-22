"""One inbound call. Tenant id is fixed at construction from the verified call."""

from __future__ import annotations

from dataclasses import dataclass

from northcrest_sales.receptionist.guards import (
    ArgumentGuard,
    ClaimGuard,
    EmergencyClassifier,
    EmergencyGate,
    NeverEmergency,
    ToolPermission,
    TransferCue,
)
from northcrest_sales.receptionist.slots import CallerSlots, SpeechFormatter
from northcrest_sales.receptionist.state_machine import CallEvent, CallState, CallStateMachine
from northcrest_sales.receptionist.tools import tools_for

SAFETY_LINE = "Please get to a safe place and call 911 or your utility now. I am alerting the on-call team."
# Placeholder for Arnold or counsel. NV and CA recording and AI wording is not confirmed.
GREETING_PLACEHOLDER = (
    "Thanks for calling {company}. This is an AI assistant, and this call is recorded "
    "for quality and scheduling. [PLACEHOLDER: owner or counsel must confirm NV and CA wording.] "
    "How can I help?"
)


@dataclass(frozen=True)
class TurnDecision:
    state: CallState
    speak: str
    allowed_tools: tuple[str, ...]
    missing_slots: tuple[str, ...]
    emergency: bool = False
    transfer: bool = False
    blocked_claim: str = ""


class CallSession:
    """Applies code rules to one call. Does not open a network socket."""

    def __init__(
        self,
        tenant_id: str,
        *,
        company_name: str = "the office",
        booking_enabled: bool = False,
        classifier: EmergencyClassifier | None = None,
        transfer_number: str = "",
    ) -> None:
        if not str(tenant_id or "").strip():
            raise ValueError("tenant_id must come from the verified call")
        self.tenant_id = tenant_id
        self.company_name = company_name
        self.transfer_number = transfer_number
        self.slots = CallerSlots()
        self.machine = CallStateMachine(booking_enabled=booking_enabled)
        self.speech = SpeechFormatter()
        self._emergency = EmergencyGate()
        self._classifier = classifier or NeverEmergency()
        self._transfer = TransferCue()
        self._tools = ToolPermission()
        self._arguments = ArgumentGuard()
        self._claims = ClaimGuard()

    def greeting(self) -> str:
        return GREETING_PLACEHOLDER.format(company=self.company_name)

    def hear(
        self,
        text: str,
        *,
        slots: dict[str, str] | None = None,
        correction: tuple[str, str] | None = None,
        reply: str = "",
        tool_results: list[dict] | None = None,
        service_issue: bool = False,
        faq_done: bool = False,
        in_area: bool | None = None,
        wants_booking: bool = False,
        out_of_scope: bool = False,
    ) -> TurnDecision:
        heard = str(text or "").strip()
        blocked = self._override(heard, out_of_scope)
        if blocked is not None:
            return blocked
        self._collect(slots, correction)
        self._advance(heard, service_issue, faq_done, in_area, wants_booking)
        spoken = self._claims.speakable(reply, tool_results or [])
        claim = "" if spoken == reply or not reply else spoken
        spec = self.machine.spec()
        return TurnDecision(
            state=self.machine.state,
            speak=spoken,
            allowed_tools=spec.allowed_tools,
            missing_slots=self.slots.missing(spec.required_slots),
            blocked_claim=claim,
        )

    def guard_reply(self, reply: str, tool_results: list[dict] | None = None) -> TurnDecision:
        spoken = self._claims.speakable(reply, tool_results or [])
        claim = "" if spoken == reply else spoken
        spec = self.machine.spec()
        return TurnDecision(
            state=self.machine.state,
            speak=spoken,
            allowed_tools=spec.allowed_tools,
            missing_slots=self.slots.missing(spec.required_slots),
            blocked_claim=claim,
        )

    def allow_tool(self, name: str, arguments: dict | None) -> str:
        permission = self._tools.check(self.machine.state, name)
        if not permission.allowed:
            return permission.reason
        arguments_ok = self._arguments.check(name, arguments)
        return "" if arguments_ok.allowed else arguments_ok.reason

    def readback(self) -> str:
        parts = []
        if self.slots.filled("caller_name"):
            parts.append(self.slots.get("caller_name"))
        if self.slots.filled("callback_phone"):
            parts.append(self.speech.phone(self.slots.get("callback_phone")))
        if self.slots.filled("street_address"):
            parts.append(self.speech.address(self.slots.get("street_address")))
        if self.slots.filled("appointment_time"):
            parts.append(self.slots.get("appointment_time"))
        return ", ".join(parts)

    def llm_tools(self):
        return tools_for(self.machine.spec().allowed_tools)

    def _override(self, heard: str, out_of_scope: bool) -> TurnDecision | None:
        if heard and self._emergency.triggered(heard, self._classifier):
            self.machine.apply(CallEvent.EMERGENCY)
            return self._decision(SAFETY_LINE, emergency=True)
        if self._should_transfer(heard, out_of_scope):
            self.machine.apply(CallEvent.TRANSFER)
            line = "Let me connect you with someone who can help."
            return self._decision(line, transfer=True)
        if not heard and self.machine.state is not CallState.GREET:
            self.machine.apply(CallEvent.MISUNDERSTOOD)
            if self.machine.state is CallState.TRANSFER:
                return self._decision("Let me connect you with someone who can help.", transfer=True)
        return None

    def _should_transfer(self, heard: str, out_of_scope: bool) -> bool:
        if not heard:
            return False
        if out_of_scope or self._transfer.wants_human(heard) or self._transfer.sounds_angry(heard):
            return True
        return False

    def _collect(self, slots: dict[str, str] | None, correction: tuple[str, str] | None) -> None:
        if slots:
            self.slots.apply(slots)
        if correction:
            self.slots.correct(correction[0], correction[1])

    def _advance(
        self,
        heard: str,
        service_issue: bool,
        faq_done: bool,
        in_area: bool | None,
        wants_booking: bool,
    ) -> None:
        state = self.machine.state
        if state is CallState.GREET and heard:
            self.machine.apply(CallEvent.CALLER_SPOKE)
            state = self.machine.state
        if state is CallState.UNDERSTAND:
            self._leave_understand(service_issue, faq_done)
            state = self.machine.state
        if state is CallState.TRIAGE and in_area is not None:
            self.machine.apply(CallEvent.IN_AREA if in_area else CallEvent.OUT_OF_AREA)
            state = self.machine.state
        if state is CallState.COLLECT:
            self._leave_collect(wants_booking)

    def _leave_understand(self, service_issue: bool, faq_done: bool) -> None:
        if faq_done:
            self.machine.apply(CallEvent.FAQ_DONE)
            return
        ready = not self.slots.missing(("problem_summary", "trade"))
        if service_issue or ready:
            self.machine.apply(CallEvent.SERVICE_ISSUE)

    def _leave_collect(self, wants_booking: bool) -> None:
        if self.slots.missing(("caller_name", "callback_phone", "street_address")):
            return
        if wants_booking:
            self.machine.apply(CallEvent.WANTS_BOOKING)
            return
        self.machine.apply(CallEvent.CALLBACK_ONLY)

    def _decision(self, speak: str, *, emergency: bool = False, transfer: bool = False) -> TurnDecision:
        spec = self.machine.spec()
        return TurnDecision(
            state=self.machine.state,
            speak=speak,
            allowed_tools=spec.allowed_tools,
            missing_slots=self.slots.missing(spec.required_slots),
            emergency=emergency,
            transfer=transfer,
        )
