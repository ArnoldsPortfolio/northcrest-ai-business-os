"""One inbound call. Tenant id is fixed at construction from the verified call."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from northcrest_sales.receptionist.company import CompanySettings, FactDesk
from northcrest_sales.receptionist.fakes import FakeAvailability, FakeBooking, FakeTransfer
from northcrest_sales.receptionist.guards import (
    ClaimGuard,
    EmergencyClassifier,
    EmergencyGate,
    NeverEmergency,
)
from northcrest_sales.receptionist.label import PersonLabel
from northcrest_sales.receptionist.offers import OfferGuard
from northcrest_sales.receptionist.slots import CallerSlots, SpeechFormatter
from northcrest_sales.receptionist.state_machine import CallEvent, CallState, CallStateMachine
from northcrest_sales.receptionist.tools import tools_for
from northcrest_sales.receptionist.transfer import TransferControl
from northcrest_sales.receptionist.verifier import (
    ProposedToolCall,
    VerifierDecision,
    VerifierRequest,
    caller_said_yes,
    decide_receptionist_tool_call,
)

_LOG = logging.getLogger("northcrest.receptionist.verifier")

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
    facts: bool = False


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
        published_fee: str = "",
        settings: CompanySettings | None = None,
        transfer_port=None,
        availability=None,
        booking=None,
        person_matcher=None,
    ) -> None:
        if not str(tenant_id or "").strip():
            raise ValueError("tenant_id must come from the verified call")
        self.tenant_id = tenant_id
        self.company_name = company_name
        self.transfer_number = transfer_number
        self.booking_enabled = booking_enabled
        self.settings = settings or CompanySettings(visit_fee=published_fee)
        self.published_fee = published_fee or self.settings.visit_fee
        self.facts = FactDesk()
        self.slots = CallerSlots()
        self.machine = CallStateMachine(booking_enabled=booking_enabled)
        self.speech = SpeechFormatter()
        self.transfer_port = transfer_port or FakeTransfer()
        self.availability = availability or FakeAvailability()
        self.booking = booking or FakeBooking(enabled=booking_enabled)
        self.transfer = TransferControl(self.transfer_port, published_fee=published_fee)
        self.offers = OfferGuard()
        self.last_availability: dict = {}
        self.offered_slot_ids: tuple[str, ...] = ()
        self.verifier_blocks = 0
        self.tools_called_this_turn: tuple[str, ...] = ()
        self.transfer_outcome = ""
        self.person_label: PersonLabel | None = None
        self.person_matcher = person_matcher
        self.embedding_needs_person = False
        self.embedding_strong = False
        self.embedding_reason = ""
        self.embedding_message = ""
        self.embedding_applied = False
        self.embedding_timed_out = False
        self.embedding_failed = False
        self._match_future = None
        self._match_started = 0.0
        self.transfer_summary = ""
        self.urgent_callback = False
        self._emergency = EmergencyGate()
        self._classifier = classifier or NeverEmergency()
        self._claims = ClaimGuard(published_fee)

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
        fact = self.facts.answer(heard, self.settings)
        if fact:
            self._collect(slots, correction)
            return self._fact_decision(fact)
        self._collect(slots, correction)
        self._note_confirmation(heard)
        self._advance(heard, service_issue, faq_done, in_area, wants_booking)
        spoken = self._claims.speakable(reply, tool_results or [])
        spoken = self.offers.check(spoken, self.last_availability)
        claim = "" if spoken == reply or not reply else spoken
        spec = self.machine.spec()
        return TurnDecision(
            state=self.machine.state,
            speak=spoken,
            allowed_tools=self._allowed(spec.allowed_tools),
            missing_slots=self.slots.missing(spec.required_slots),
            blocked_claim=claim,
        )

    def guard_reply(self, reply: str, tool_results: list[dict] | None = None) -> TurnDecision:
        spoken = self._claims.speakable(reply, tool_results or [])
        spoken = self.offers.check(spoken, self.last_availability or _slot_facts(tool_results))
        claim = "" if spoken == reply else spoken
        spec = self.machine.spec()
        return TurnDecision(
            state=self.machine.state,
            speak=spoken,
            allowed_tools=self._allowed(spec.allowed_tools),
            missing_slots=self.slots.missing(spec.required_slots),
            blocked_claim=claim,
        )

    def allow_tool(self, name: str, arguments: dict | None) -> str:
        """Return an empty string when the tool may run, otherwise the reason code.

        Args:
            name: The proposed tool name.
            arguments: The proposed tool arguments. Tenant id must not appear here.

        Returns:
            An empty string when allowed, otherwise the stable reason code.
        """
        decision = self.verify_tool(name, arguments)
        return "" if decision.allowed else decision.reason_code

    def verify_tool(self, name: str, arguments: dict | None, heard_text: str = "") -> VerifierDecision:
        """Check a proposed tool against this call before it runs.

        Args:
            name: The proposed tool name.
            arguments: The proposed tool arguments, or None.
            heard_text: The latest caller utterance, used only for must-do transfer rules.

        Returns:
            The typed verifier decision. A failed check is logged with the reason
            code and operator message, and without caller personal data.
        """
        call = ProposedToolCall(name, arguments or {})
        decision = decide_receptionist_tool_call(self._verifier_request(call, heard_text))
        self.tools_called_this_turn = self.tools_called_this_turn + (name,)
        if not decision.allowed:
            _LOG.info("receptionist verifier %s %s", decision.reason_code, decision.message)
            self.verifier_blocks += 1
        return decision

    def verify_no_tool(self, heard_text: str = "") -> VerifierDecision:
        """Check a turn that proposed no tool.

        Args:
            heard_text: The latest caller utterance.

        Returns:
            Allow when no tool is needed, or require transfer on a must-do turn.
        """
        return decide_receptionist_tool_call(self._verifier_request(None, heard_text))

    def verify_reply(self, heard_text: str, reply_text: str, tool_result: dict | None = None) -> VerifierDecision:
        """Check a spoken reply for a promised transfer or an unsupported claim.

        Args:
            heard_text: The latest caller utterance.
            reply_text: The model reply. The operator message is not spoken.
            tool_result: The tool result from this turn, if any.

        Returns:
            Require transfer_to_human for a promised transfer, or block an unsupported claim.
        """
        results = (tool_result,) if isinstance(tool_result, dict) and tool_result else ()
        request = self._verifier_request(None, heard_text)
        request = VerifierRequest(
            state=request.state,
            slots=request.slots,
            caller_confirmed=request.caller_confirmed,
            offered_slot_ids=request.offered_slot_ids,
            booking_enabled=request.booking_enabled,
            tool_failures=request.tool_failures,
            block_turns=request.block_turns,
            heard_text=request.heard_text,
            tenant_id=request.tenant_id,
            published_fee=request.published_fee,
            reply_text=reply_text,
            tool_results=results,
            tools_called=self.tools_called_this_turn,
            transfer_outcome=self.transfer_outcome,
            person_label=self.person_label,
            embedding_needs_person=self.embedding_needs_person,
            embedding_strong=self.embedding_strong,
            embedding_reason=self.embedding_reason,
            embedding_message=self.embedding_message,
        )
        decision = decide_receptionist_tool_call(request)
        if not decision.allowed:
            _LOG.info("receptionist verifier %s %s", decision.reason_code, decision.message)
        return decision

    def run_tool(self, name: str, arguments: dict | None) -> dict:
        args = arguments if isinstance(arguments, dict) else {}
        if name == "get_availability":
            result = self.availability.get_availability(
                str(args.get("job_type") or ""),
                str(args.get("address") or ""),
                str(args.get("earliest_date") or ""),
            )
            self.last_availability = result
            self.offered_slot_ids = tuple(str(row.get("slot_id") or "") for row in list(result.get("slots") or [])[:2] if row.get("slot_id"))
            return result
        if name == "book_appointment":
            details = {
                "caller_name": str(args.get("caller_name") or ""),
                "callback_phone": str(args.get("callback_phone") or ""),
                "street_address": str(args.get("street_address") or ""),
            }
            return self.booking.book_appointment(str(args.get("slot_id") or ""), details, str(args.get("problem") or ""))
        if name == "take_message":
            return self.transfer_port.take_message(
                str(args.get("reason") or ""),
                str(args.get("summary") or ""),
                str(args.get("callback_number") or ""),
            )
        if name == "transfer_to_human":
            reason = str(args.get("reason") or "model asked")
            summary = str(args.get("summary") or self.human_summary())
            plan = self.begin_transfer(reason, summary)
            status = "answered" if plan.answered else "unanswered"
            self.transfer_outcome = status
            return {"ok": True, "answered": plan.answered, "status": status, "summary": plan.summary, "started": True}
        return {"ok": False, "status": "unknown", "found": False}

    def begin_transfer(self, reason: str, summary: str):
        self.machine.apply(CallEvent.TRANSFER)
        callback = self.slots.get("callback_phone") if self.slots.filled("callback_phone") else ""
        plan = self.transfer.start(reason, summary or self.human_summary(reason), callback)
        self.transfer_summary = plan.summary
        self.urgent_callback = plan.urgent_callback
        self.transfer_outcome = "answered" if plan.answered else "unanswered"
        if not plan.answered:
            self.machine.apply(CallEvent.TRANSFER_FAILED)
        return plan

    def human_summary(self, reason: str = "") -> str:
        parts = [reason] if reason else []
        for name in ("caller_name", "callback_phone", "street_address", "problem_summary"):
            if self.slots.filled(name):
                parts.append(self.slots.get(name))
        return "; ".join(parts) or "Caller asked for a person."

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
        return tools_for(self.machine.spec().allowed_tools, booking_enabled=self.booking_enabled)

    def _allowed(self, names: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(tool.name for tool in tools_for(names, booking_enabled=self.booking_enabled))

    def _override(self, heard: str, out_of_scope: bool) -> TurnDecision | None:
        if heard and self._emergency.triggered(heard, self._classifier):
            self.machine.apply(CallEvent.EMERGENCY)
            return self._decision(SAFETY_LINE, emergency=True)
        reason = self.transfer.code_wants_transfer(heard, misses=self.machine.misses)
        if out_of_scope:
            reason = reason or "out of scope"
        if reason:
            plan = self.begin_transfer(reason, self.human_summary(reason))
            return self._decision(plan.speak, transfer=True)
        if not heard and self.machine.state is not CallState.GREET:
            self.machine.apply(CallEvent.MISUNDERSTOOD)
            if self.machine.state is CallState.TRANSFER:
                plan = self.begin_transfer("two failed attempts to understand", self.human_summary())
                return self._decision(plan.speak, transfer=True)
        if self.transfer.tool_failures >= 2:
            plan = self.begin_transfer("repeated tool failures", self.human_summary())
            return self._decision(plan.speak, transfer=True)
        return None

    def _collect(self, slots: dict[str, str] | None, correction: tuple[str, str] | None) -> None:
        if slots:
            self.slots.apply(slots)
        if correction:
            self.slots.correct(correction[0], correction[1])
            self.slots.values.pop("caller_confirmed", None)

    def _note_confirmation(self, heard: str) -> None:
        """Record an explicit yes while the call is in CONFIRM.

        Args:
            heard: The latest caller utterance.

        Returns:
            None. A correction later clears the confirmation.
        """
        if self.machine.state is not CallState.CONFIRM:
            return
        if caller_said_yes(heard):
            self.slots.values["caller_confirmed"] = "yes"
            return
        self.slots.values.pop("caller_confirmed", None)

    def _verifier_request(self, call: ProposedToolCall | None, heard_text: str) -> VerifierRequest:
        """Build a verifier request from this session.

        Args:
            call: The proposed tool call, or None when the model proposed no tool.
            heard_text: The latest caller utterance.

        Returns:
            A request whose tenant id comes from this session.
        """
        return VerifierRequest(
            state=self.machine.state,
            slots=dict(self.slots.values),
            caller_confirmed=self.slots.get("caller_confirmed").lower() in {"yes", "true", "1"},
            offered_slot_ids=self.offered_slot_ids,
            booking_enabled=self.booking_enabled,
            tool_failures=self.transfer.tool_failures,
            block_turns=self.verifier_blocks,
            heard_text=heard_text,
            tenant_id=self.tenant_id,
            published_fee=self.published_fee,
            tool_call=call,
            tools_called=self.tools_called_this_turn,
            transfer_outcome=self.transfer_outcome,
            person_label=self.person_label,
            embedding_needs_person=self.embedding_needs_person,
            embedding_strong=self.embedding_strong,
            embedding_reason=self.embedding_reason,
            embedding_message=self.embedding_message,
        )

    def start_person_match(self, sentence: str) -> None:
        """Start the caller-sentence match without waiting.

        Args:
            sentence: The caller sentence.

        Returns:
            None. A missing matcher leaves the turn on labels and code rules.
        """
        self.embedding_needs_person = False
        self.embedding_strong = False
        self.embedding_reason = ""
        self.embedding_message = ""
        self.embedding_applied = False
        self.embedding_timed_out = False
        self.embedding_failed = False
        self._match_future = None
        if self.person_matcher is None:
            return
        self._match_started = time.perf_counter()
        self._match_future = self.person_matcher.start(self.tenant_id, sentence)

    def finish_person_match(self) -> None:
        """Apply the match when the match itself finished within its time limit.

        Args:
            None.

        Returns:
            None. A timeout or error records an operator message and is ignored.
            A match that finished within the limit is used even when Luna took longer.
        """
        if self._match_future is None or self.person_matcher is None:
            return
        result = self.person_matcher.finish(self._match_future, started=self._match_started)
        self.embedding_message = result.message
        self._match_future = None
        self.embedding_timed_out = result.timed_out
        self.embedding_failed = result.failed and not result.timed_out
        if result.timed_out or result.failed:
            _LOG.info("receptionist verifier embedding_ignored %s", result.message)
            return
        self.embedding_applied = True
        if not result.needs_person:
            return
        self.embedding_needs_person = True
        self.embedding_strong = result.strong
        self.embedding_reason = result.reason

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

    def _fact_decision(self, speak: str) -> TurnDecision:
        spec = self.machine.spec()
        checked = self.guard_reply(speak, [_area_tool(speak)])
        return TurnDecision(
            state=self.machine.state,
            speak=checked.speak,
            allowed_tools=self._allowed(spec.allowed_tools),
            missing_slots=self.slots.missing(spec.required_slots),
            facts=True,
            blocked_claim=checked.blocked_claim,
        )

    def _decision(self, speak: str, *, emergency: bool = False, transfer: bool = False) -> TurnDecision:
        spec = self.machine.spec()
        return TurnDecision(
            state=self.machine.state,
            speak=speak,
            allowed_tools=self._allowed(spec.allowed_tools),
            missing_slots=self.slots.missing(spec.required_slots),
            emergency=emergency,
            transfer=transfer,
        )


def _area_tool(speak: str) -> dict:
    if "is not in our service area" in speak:
        return {"in_area": False}
    if "is in our service area" in speak:
        return {"in_area": True}
    return {"in_area": None}


def _slot_facts(tool_results: list[dict] | None) -> dict:
    for row in tool_results or []:
        if isinstance(row, dict) and row.get("slots"):
            return row
    return {}
