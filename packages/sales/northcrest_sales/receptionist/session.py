"""One inbound call. Tenant id is fixed at construction from the verified call."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from northcrest_sales.receptionist.area import AreaLookup, ServiceAreaCheck, SettingsAreaLookup
from northcrest_sales.receptionist.availability import fill_availability_arguments
from northcrest_sales.receptionist.booking import fill_booking_arguments
from northcrest_sales.receptionist.choice import match_offered_slot, offered_slot_id
from northcrest_sales.receptionist.company import CompanySettings, FactDesk
from northcrest_sales.receptionist.extract import apply_speech, trade_cue_is_weak, trade_from_text, zip_update
from northcrest_sales.receptionist.fakes import FakeAvailability, FakeBooking, FakeTransfer
from northcrest_sales.receptionist.guards import (
    ClaimGuard,
    EmergencyClassifier,
    EmergencyGate,
    NeverEmergency,
)
from northcrest_sales.receptionist.intent import booking_intent
from northcrest_sales.receptionist.label import LABEL_REASONS, PersonLabel
from northcrest_sales.receptionist.offers import OfferGuard
from northcrest_sales.receptionist.ordinary import visit_request
from northcrest_sales.receptionist.reported import AcceptedFacts
from northcrest_sales.receptionist.slots import CallerSlots, SpeechFormatter
from northcrest_sales.receptionist.state_machine import CallEvent, CallState, CallStateMachine
from northcrest_sales.receptionist.summary import TransferSummary
from northcrest_sales.receptionist.tools import BOOKING_TOOLS, tools_for
from northcrest_sales.receptionist.transfer import OPERATOR_MESSAGES, TransferControl, TransferPlan
from northcrest_sales.receptionist.verifier import (
    RECOVERABLE_REASONS,
    ProposedToolCall,
    VerifierDecision,
    VerifierRequest,
    caller_said_yes,
    decide_receptionist_tool_call,
)
from northcrest_sales.receptionist.when import preferred_date

_LOG = logging.getLogger("northcrest.receptionist.verifier")
_AREA_LOG = logging.getLogger("northcrest.receptionist.area")
_INTENT_LOG = logging.getLogger("northcrest.receptionist.intent")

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
        area_lookup: AreaLookup | None = None,
        person_matcher=None,
    ) -> None:
        if not str(tenant_id or "").strip():
            raise ValueError("tenant_id must come from the verified call")
        self.tenant_id = tenant_id
        self.company_name = company_name
        self.transfer_number = transfer_number
        self.booking_enabled = booking_enabled
        self.settings = settings or CompanySettings(visit_fee=published_fee)
        self.area_lookup = area_lookup or SettingsAreaLookup(self.settings)
        self.area_check = ServiceAreaCheck(self.area_lookup)
        self.in_area: bool | None = None
        self.area_status = "unknown"
        self.wants_booking = False
        self.booking_closed = False
        self.person_reason = "none"
        self.published_fee = published_fee or self.settings.visit_fee
        self.facts = FactDesk()
        self.slots = CallerSlots()
        self.machine = CallStateMachine(booking_enabled=booking_enabled)
        self.speech = SpeechFormatter()
        self.transfer_port = transfer_port or FakeTransfer()
        self.availability = availability or FakeAvailability()
        self.booking = booking or FakeBooking(enabled=booking_enabled)
        self.transfer = TransferControl(self.transfer_port, published_fee=published_fee)
        self._summary = TransferSummary()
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
        self.needs_follow_up = False
        self.last_transfer_plan: TransferPlan | None = None
        self.emergency_active = False
        self.safety_announced = False
        self._transfer_in_progress = False
        self._transfer_finished = False
        self._emergency = EmergencyGate()
        self._classifier = classifier or NeverEmergency()
        self._claims = ClaimGuard(published_fee)
        self.caller_turns: list[str] = []
        self.fact_turns: dict[str, int] = {}
        self.name_from_quote = False
        self.readback_fingerprint = ""
        self.confirmed_fingerprint = ""
        self.confirm_reasked = False
        self.facts_applied_this_turn = False
        self.pending_time_text = ""
        self.trade_from_quote = False
        self.trade_weak = False
        self.visit_booked = False
        self.job_type = ""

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
        self.facts_applied_this_turn = False
        if heard:
            self.caller_turns.append(heard)
        if self.emergency_active:
            return self._decision(SAFETY_LINE, emergency=True, transfer=True)
        blocked = self._override(heard, out_of_scope)
        if blocked is not None:
            return blocked
        zip_action = zip_update(self.slots, heard)
        apply_speech(self.slots, heard)
        self._note_trade_strength(heard)
        self._collect(slots, correction)
        if zip_action == "ask":
            _AREA_LOG.info("receptionist area zip_unclear The caller stated more than one ZIP, so the receptionist asks which ZIP is theirs.")
            asked = self._decision("Which ZIP code is the service address?")
            return TurnDecision(
                state=asked.state,
                speak=asked.speak,
                allowed_tools=asked.allowed_tools,
                missing_slots=asked.missing_slots,
                facts=True,
            )
        resolved_area = self._resolve_area(in_area)
        resolved_booking = self._resolve_booking(heard, wants_booking)
        fact = self.facts.answer(heard, self.settings)
        if fact:
            self._advance(heard, service_issue, faq_done, resolved_area, resolved_booking)
            return self._fact_decision(fact)
        self._note_confirmation(heard)
        self._note_slot_choice(heard)
        booked = self._after_booked_visit(heard)
        if booked is not None:
            return booked
        self._advance(heard, service_issue, faq_done, resolved_area, resolved_booking)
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
        if name == "get_availability" and decision.allowed:
            self._store_known_trade(str((arguments or {}).get("job_type") or ""))
        self.tools_called_this_turn = self.tools_called_this_turn + (name,)
        if not decision.allowed:
            _LOG.info("receptionist verifier %s %s", decision.reason_code, decision.message)
            if decision.reason_code not in RECOVERABLE_REASONS:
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
            in_area=self.in_area,
            wants_booking=self.wants_booking,
            person_reason=self.person_reason,
            person_label=self.person_label,
            embedding_needs_person=self.embedding_needs_person,
            embedding_strong=self.embedding_strong,
            embedding_reason=self.embedding_reason,
            embedding_message=self.embedding_message,
            name_from_quote=self.name_from_quote or not self.slots.filled("caller_name"),
            trade_weak=self.trade_weak and not self.trade_from_quote,
            visit_booked=self.visit_booked,
        )
        decision = decide_receptionist_tool_call(request)
        if not decision.allowed:
            _LOG.info("receptionist verifier %s %s", decision.reason_code, decision.message)
        return decision

    def run_tool(self, name: str, arguments: dict | None) -> dict:
        if self.emergency_active:
            return {
                "ok": False,
                "status": "emergency_active",
                "reason": "emergency_active",
                "found": False,
                "message": "An emergency is active on this call, so model-requested tools are blocked.",
            }
        args = arguments if isinstance(arguments, dict) else {}
        if name == "get_availability":
            filled = fill_availability_arguments(
                trade=self.slots.get("trade"),
                street_address=self.slots.get("street_address"),
                job_type=str(args.get("job_type") or ""),
                address=str(args.get("address") or ""),
                trade_weak=self.trade_weak and not self.trade_from_quote,
            )
            if filled.allowed:
                self._store_known_trade(filled.job_type)
            result = self.availability.get_availability(
                self.slots.get("trade") or filled.job_type or str(args.get("job_type") or ""),
                filled.address or str(args.get("address") or ""),
                self._lookup_date(str(args.get("earliest_date") or "")),
            )
            self.last_availability = result
            self.offered_slot_ids = tuple(str(row.get("slot_id") or "") for row in list(result.get("slots") or [])[:2] if row.get("slot_id"))
            self._rematch_stored_choice()
            return result
        if name == "book_appointment":
            filled = fill_booking_arguments(
                caller_name=self.slots.get("caller_name"),
                callback_phone=self.slots.get("callback_phone"),
                street_address=self.slots.get("street_address"),
                problem=self.slots.get("problem_summary"),
                trade=self.slots.get("trade"),
                proposed_name=str(args.get("caller_name") or ""),
                proposed_phone=str(args.get("callback_phone") or ""),
                proposed_address=str(args.get("street_address") or ""),
                proposed_problem=str(args.get("problem") or ""),
                trade_weak=self.trade_weak and not self.trade_from_quote,
            )
            details = {
                "caller_name": filled.caller_name or str(args.get("caller_name") or ""),
                "callback_phone": filled.callback_phone or str(args.get("callback_phone") or ""),
                "street_address": filled.street_address or str(args.get("street_address") or ""),
            }
            problem = filled.problem or str(args.get("problem") or "")
            return self.booking.book_appointment(str(args.get("slot_id") or ""), details, problem)
        if name == "take_message":
            return self.transfer_port.take_message(
                str(args.get("reason") or ""),
                str(args.get("summary") or ""),
                str(args.get("callback_number") or ""),
            )
        if name == "transfer_to_human":
            reason = str(args.get("reason") or "model asked")
            plan = self.begin_transfer(reason, self.human_summary(reason))
            result = plan.tool_result()
            result["started"] = True
            result["status"] = "answered" if plan.answered else result.get("status") or "unanswered"
            self.transfer_outcome = "answered" if plan.answered else "unanswered"
            return result
        return {"ok": False, "status": "unknown", "found": False}

    def begin_transfer(self, reason: str, summary: str) -> TransferPlan:
        """Start one transfer for this call. Model, code, and verifier all use this.

        Args:
            reason: Why this call is being transferred.
            summary: The short summary for the human.

        Returns:
            The transfer plan. A second call while a transfer is in progress or
            already finished returns the first plan and does not dial again.
        """
        held = self._existing_transfer()
        if held is not None:
            return held
        self._transfer_in_progress = True
        try:
            return self._run_transfer(reason, summary)
        finally:
            self._transfer_in_progress = False
            self._transfer_finished = True

    def _existing_transfer(self) -> TransferPlan | None:
        """Return the current plan when a transfer must not start again.

        Args:
            None.

        Returns:
            The in-progress or finished plan, or None when a transfer may start.
        """
        if not (self._transfer_in_progress or self._transfer_finished):
            return None
        if self.last_transfer_plan is not None:
            return self.last_transfer_plan
        return TransferPlan(
            speak="",
            summary=self.transfer_summary,
            reason="already started",
            answered=False,
            urgent_callback=self.urgent_callback,
            operator_message=OPERATOR_MESSAGES["already_started"],
            status="already_started",
        )

    def _run_transfer(self, reason: str, summary: str) -> TransferPlan:
        """Move to TRANSFER, announce hold inside TransferControl, then dial.

        Args:
            reason: Why this call is being transferred.
            summary: The short summary for the human.

        Returns:
            The completed transfer plan.
        """
        if self.machine.state is CallState.EMERGENCY:
            self.machine.apply(CallEvent.SAFETY_DONE)
        self.machine.apply(CallEvent.TRANSFER)
        callback = self.slots.get("callback_phone") if self.slots.filled("callback_phone") else ""
        plan = self.transfer.start(
            reason,
            self.human_summary(reason),
            callback,
            hold=not self.emergency_active,
            emergency=self.emergency_active,
        )
        self.last_transfer_plan = plan
        self.transfer_summary = plan.summary
        self.urgent_callback = plan.urgent_callback
        self.needs_follow_up = plan.needs_follow_up
        self.transfer_outcome = "answered" if plan.answered else "unanswered"
        if not plan.answered:
            self.machine.apply(CallEvent.TRANSFER_FAILED)
        return plan

    def human_summary(self, reason: str = "") -> str:
        """Build the human summary from collected slots.

        Args:
            reason: Why this call is being transferred.

        Returns:
            A summary that names unknown fields as unknown. Model text is not used.
        """
        return self._summary.build(self.slots, reason)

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
        if self.emergency_active:
            return ()
        return tools_for(self._allowed(self.machine.spec().allowed_tools), booking_enabled=self.booking_enabled)

    def _allowed(self, names: tuple[str, ...]) -> tuple[str, ...]:
        if self.emergency_active:
            return ()
        allowed = tuple(tool.name for tool in tools_for(names, booking_enabled=self.booking_enabled))
        if self.in_area is False or not self.wants_booking or self._person_flagged():
            allowed = tuple(name for name in allowed if name not in BOOKING_TOOLS)
        if self.machine.state is CallState.CONFIRM and not self.offered_slot_ids:
            allowed = tuple(name for name in allowed if name != "book_appointment")
        if self.visit_booked:
            allowed = tuple(name for name in allowed if name != "book_appointment")
        return allowed

    def _person_flagged(self) -> bool:
        """Return whether this turn is already flagged for a person.

        Args:
            None.

        Returns:
            True when a valid label or a strong sentence match needs a person.
        """
        label = self.person_label
        if label is not None and label.valid and label.needs_person:
            return True
        return bool(self.embedding_needs_person and self.embedding_strong)

    def _override(self, heard: str, out_of_scope: bool) -> TurnDecision | None:
        if heard and self._emergency.triggered(heard, self._classifier):
            self.machine.apply(CallEvent.EMERGENCY)
            self.emergency_active = True
            self.safety_announced = True
            plan = self.begin_transfer("emergency", self.human_summary("emergency"))
            return self._decision(_emergency_speak(plan), emergency=True, transfer=True)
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
        if self.machine.state is not CallState.CONFIRM or not self.readback_fingerprint:
            self._clear_confirmation()
            return
        if self.readback_fingerprint != self._booking_fingerprint():
            self._clear_confirmation()
            return
        if caller_said_yes(heard):
            self.slots.values["caller_confirmed"] = "yes"
            self.confirmed_fingerprint = self.readback_fingerprint
            return
        self._clear_confirmation()

    def mark_visit_booked(self) -> None:
        """Close the call after a successful booking.

        Args:
            None.

        Returns:
            None. The same visit is not offered again.
        """
        self.visit_booked = True
        if self.machine.state is CallState.CONFIRM:
            self.machine.apply(CallEvent.CONFIRMED)
        _INTENT_LOG.info("receptionist booking visit_booked The visit is booked and the call is closed.")

    def lookup_openings_if_ready(self) -> dict:
        """Run the availability lookup when offer-times details are already valid.

        Args:
            None.

        Returns:
            The stored availability result, or an empty dict when no lookup ran.
            Code owns this lookup so the model does not have to call the tool first.
        """
        if self.machine.state is not CallState.OFFER_TIMES or self.offered_slot_ids:
            return {}
        if self.in_area is not True or not self.wants_booking or self._person_flagged():
            return {}
        if not self.slots.filled("trade") or not self.slots.filled("street_address"):
            return {}
        result = self.run_tool(
            "get_availability",
            {
                "job_type": self.slots.get("trade"),
                "address": self.slots.get("street_address"),
                "earliest_date": self._lookup_date(""),
            },
        )
        _INTENT_LOG.info("receptionist availability code_lookup Code looked up openings before the model reply.")
        return result if isinstance(result, dict) else {}

    def stored_openings_line(self) -> str:
        """Build a truthful line from the stored availability result.

        Args:
            None.

        Returns:
            The offered openings, or the read-back when a slot is already chosen.
            Empty when no openings are stored.
        """
        if self.slots.filled("selected_slot_id"):
            return self._readback_line()
        spoken = [str(row.get("spoken") or "") for row in list(self.last_availability.get("slots") or [])[:2] if row.get("spoken")]
        if not spoken:
            return ""
        if len(spoken) == 1:
            return f"I have {spoken[0]}. Does that work?"
        return f"I have {spoken[0]} or {spoken[1]}. Which works better?"

    def mark_readback(self, spoken: str) -> None:
        """Open the booking read-back after the caller has heard the current details.

        Args:
            spoken: The reply just spoken. Empty speech does not open a read-back.

        Returns:
            None. A later yes can confirm only this fingerprint.
        """
        if self.machine.state is not CallState.CONFIRM or not str(spoken or "").strip():
            return
        if not self.slots.filled("selected_slot_id"):
            return
        self.readback_fingerprint = self._booking_fingerprint()
        _INTENT_LOG.info("receptionist confirm readback_open The booking read-back is open for the current details.")

    def unclear_confirmation(self, heard: str) -> str:
        """Re-ask once when the caller did not clearly confirm the open read-back.

        Args:
            heard: The latest caller utterance.

        Returns:
            A plain re-ask the first time the yes is unclear. Empty otherwise.
        """
        if self.machine.state is not CallState.CONFIRM or not self.readback_fingerprint:
            return ""
        if self._confirmation_matches() or caller_said_yes(heard):
            return ""
        if self.confirm_reasked:
            return ""
        self.confirm_reasked = True
        _INTENT_LOG.info("receptionist confirm unclear_yes The caller did not clearly confirm, so the read-back is asked once more.")
        return "Please say yes if those details are right."

    def _booking_fingerprint(self) -> str:
        """Return the details a booking yes must match.

        Args:
            None.

        Returns:
            Slot id, name, phone, and street joined into one fingerprint.
        """
        return "|".join(
            (
                self.slots.get("selected_slot_id"),
                self.slots.get("caller_name"),
                self.slots.get("callback_phone"),
                self.slots.get("street_address"),
            )
        )

    def _confirmation_matches(self) -> bool:
        """Return whether the stored yes matches the current read-back.

        Args:
            None.

        Returns:
            True only when the yes was given for the current slot, name, phone, and address.
        """
        return bool(self.confirmed_fingerprint) and self.confirmed_fingerprint == self._booking_fingerprint() == self.readback_fingerprint

    def _clear_confirmation(self) -> None:
        """Drop a yes that no longer answers the current read-back.

        Args:
            None.

        Returns:
            None.
        """
        self.slots.values.pop("caller_confirmed", None)
        self.confirmed_fingerprint = ""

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
            caller_confirmed=self._confirmation_matches(),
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
            in_area=self.in_area,
            wants_booking=self.wants_booking,
            person_reason=self.person_reason,
            person_label=self.person_label,
            embedding_needs_person=self.embedding_needs_person,
            embedding_strong=self.embedding_strong,
            embedding_reason=self.embedding_reason,
            embedding_message=self.embedding_message,
            name_from_quote=self.name_from_quote or not self.slots.filled("caller_name"),
            trade_weak=self.trade_weak and not self.trade_from_quote,
            visit_booked=self.visit_booked,
        )

    def note_person_label(self, fields: dict | None, *, valid: bool) -> PersonLabel:
        """Store the person label from the structured reply.

        Args:
            fields: Parsed structured fields, or None.
            valid: True when the structured reply itself was valid.

        Returns:
            The stored label. A missing or unknown reason is invalid and does
            not transfer. Yes or no is derived from the reason.
        """
        reason = str((fields or {}).get("person_reason") or "").strip()
        summary = str((fields or {}).get("person_summary") or "").strip()
        if not valid or reason not in LABEL_REASONS:
            label = PersonLabel(False, "none", "", False, "The person label was missing or invalid and was ignored.")
            self.person_label = label
            self.person_reason = "none"
            return label
        label = PersonLabel(reason != "none", reason, summary, True, "The person label was read and was not spoken.")
        self.person_label = label
        self.person_reason = reason
        return label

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
        self._leave_greet(heard)
        self._leave_understand_if_needed(service_issue, faq_done)
        self._apply_area(in_area)
        self._leave_collect_if_needed(wants_booking)
        self._leave_offer_if_needed()
        self._leave_offer_for_callback(wants_booking)
        self._leave_confirm_for_booking(wants_booking)

    def _leave_greet(self, heard: str) -> None:
        """Move from GREET to UNDERSTAND after the caller speaks.

        Args:
            heard: The latest caller utterance.

        Returns:
            None. An empty greeting turn stays in GREET.
        """
        if self.machine.state is CallState.GREET and heard:
            self.machine.apply(CallEvent.CALLER_SPOKE)

    def _leave_understand_if_needed(self, service_issue: bool, faq_done: bool) -> None:
        """Leave UNDERSTAND when the trade is known or the FAQ is done.

        Args:
            service_issue: True when the caller already named a service problem.
            faq_done: True when a fact answer finished the call.

        Returns:
            None. Other states are left unchanged.
        """
        if self.machine.state is CallState.UNDERSTAND:
            self._leave_understand(service_issue, faq_done)

    def _apply_area(self, in_area: bool | None) -> None:
        """Leave TRIAGE, or close a later booking state, from the area check.

        Args:
            in_area: True, False, or None when the ZIP is unknown.

        Returns:
            None. Unknown stays in the current state.
        """
        if in_area is None:
            return
        state = self.machine.state
        if state is CallState.TRIAGE:
            self.machine.apply(CallEvent.IN_AREA if in_area else CallEvent.OUT_OF_AREA)
            return
        if state is CallState.CLOSE and in_area is True and not self.visit_booked:
            self.machine.apply(CallEvent.IN_AREA)
            return
        if in_area is False and state in {CallState.COLLECT, CallState.OFFER_TIMES, CallState.CONFIRM}:
            self.machine.apply(CallEvent.OUT_OF_AREA)

    def _leave_understand(self, service_issue: bool, faq_done: bool) -> None:
        if faq_done:
            self.machine.apply(CallEvent.FAQ_DONE)
            return
        ready = not self.slots.missing(("problem_summary", "trade"))
        if service_issue or ready:
            self.machine.apply(CallEvent.SERVICE_ISSUE)

    def _leave_collect_if_needed(self, wants_booking: bool) -> None:
        """Leave COLLECT when the required caller details are filled.

        Args:
            wants_booking: True when the caller asked to book.

        Returns:
            None. Missing details keep the call in COLLECT.
        """
        if self.machine.state is CallState.COLLECT:
            self._leave_collect(wants_booking)

    def _leave_collect(self, wants_booking: bool) -> None:
        if self.slots.missing(("caller_name", "callback_phone", "street_address")):
            return
        if not self.booking_enabled:
            self.machine.apply(CallEvent.CALLBACK_ONLY)
            return
        if wants_booking and self.in_area is True:
            self.machine.apply(CallEvent.WANTS_BOOKING)
            return
        if wants_booking:
            return
        self.machine.apply(CallEvent.CALLBACK_ONLY)

    def _leave_offer_if_needed(self) -> None:
        """Move to CONFIRM after the caller picks an offered time.

        Args:
            None.

        Returns:
            None. The call stays in OFFER_TIMES until a real offered slot is chosen.
        """
        if self.machine.state is not CallState.OFFER_TIMES:
            return
        if self.slots.filled("selected_slot_id"):
            self.machine.apply(CallEvent.SLOT_SELECTED)

    def _leave_offer_for_callback(self, wants_booking: bool) -> None:
        """Leave offered times when the caller no longer wants a visit.

        Args:
            wants_booking: True when a visit may still be offered.

        Returns:
            None. A callback or refusal moves the call to the callback confirm step.
        """
        if self.machine.state is not CallState.OFFER_TIMES:
            return
        if wants_booking:
            return
        self.machine.apply(CallEvent.CALLBACK_ONLY)

    def _leave_confirm_for_booking(self, wants_booking: bool) -> None:
        """Return to OFFER_TIMES when a callback confirm later asks to book.

        Args:
            wants_booking: True when the caller asked to book.

        Returns:
            None. Booking stays closed unless this tenant is in area and booking is on.
        """
        if self.machine.state is not CallState.CONFIRM:
            return
        if not wants_booking or not self.booking_enabled or self.in_area is not True:
            return
        if self.slots.filled("selected_slot_id"):
            return
        self.machine.apply(CallEvent.WANTS_BOOKING)

    def _resolve_area(self, passed: bool | None) -> bool | None:
        """Set in_area from the session tenant's service-area check.

        Args:
            passed: An explicit test override, or None to check the collected ZIP.

        Returns:
            True, False, or None when the area stays unknown.
        """
        if passed is not None:
            self.in_area = passed
            self.area_status = "in_area" if passed else "out_of_area"
            _AREA_LOG.info("receptionist area %s %s", self.area_status, "The area was set from an explicit call fact.")
            return passed
        if not self.slots.filled("zip_or_area"):
            return self.in_area
        result = self.area_check.decide(self.tenant_id, self.slots.get("zip_or_area"))
        self.in_area = result.in_area
        self.area_status = result.status
        _AREA_LOG.info("receptionist area %s %s", result.status, result.message)
        return result.in_area

    def _resolve_booking(self, heard: str, passed: bool) -> bool:
        """Set wants_booking when the caller asks to book.

        Args:
            heard: The latest caller utterance.
            passed: An explicit test override.

        Returns:
            True when this call should offer booking times.
        """
        intent = booking_intent(
            heard,
            already=self.wants_booking or passed,
            trade_known=self.slots.filled("trade"),
            closed=self.booking_closed,
        )
        if intent.status in {"refused_booking", "callback_only", "quote_only", "person_only"}:
            self.wants_booking = False
            self.booking_closed = True
        elif intent.wants_booking or passed:
            self.wants_booking = True
            self.booking_closed = False
        else:
            self.wants_booking = False
        _INTENT_LOG.info("receptionist intent %s %s", intent.status, intent.message)
        return self.wants_booking

    def _store_known_trade(self, proposed: str) -> None:
        """Store a model trade only when it is a known trade name.

        Args:
            proposed: The model job type. A free-text job type is kept separate.

        Returns:
            None. An unknown job type does not replace the stored trade.
        """
        self.job_type = str(proposed or "").strip()
        known = _known_trade_name(proposed)
        if not known:
            _INTENT_LOG.info("receptionist trade job_type_kept The job type was not a known trade, so the stored trade stayed.")
            return
        if self.trade_weak and known != self.slots.get("trade"):
            self.slots.correct("trade", known)
            self.trade_weak = False
            _INTENT_LOG.info("receptionist trade weak_trade_replaced A weak trade guess gave way to a known trade name.")

    def _lookup_date(self, proposed: str) -> str:
        """Choose the lookup date, preferring a day the caller named.

        Args:
            proposed: The date proposed by the model, if any.

        Returns:
            The caller date when one was named. Otherwise the proposed date.
        """
        named = preferred_date(tuple(self.caller_turns))
        return named or str(proposed or "")

    def _after_booked_visit(self, heard: str) -> TurnDecision | None:
        """Keep a booked visit closed, or start a clearly new visit.

        Args:
            heard: The latest caller utterance.

        Returns:
            A message decision when the caller asks to change the booked visit.
            None when the call may continue.
        """
        if not self.visit_booked or not heard:
            return None
        if _asks_to_change_visit(heard) or self._names_a_different_booked_time(heard):
            saved = self.transfer_port.take_message("change booked visit", self.human_summary("change booked visit"), self.slots.get("callback_phone"))
            line = "That visit is already booked. I can take a message, and I cannot change it on this call."
            _INTENT_LOG.info("receptionist booking change_message A change to a booked visit was taken as a message.")
            decision = self._decision(line)
            return TurnDecision(
                state=decision.state,
                speak=line,
                allowed_tools=(),
                missing_slots=decision.missing_slots,
                facts=True,
                blocked_claim="" if saved.get("saved") else decision.blocked_claim,
            )
        if _asks_for_another_visit(heard):
            self._reopen_for_new_visit(heard)
            return None
        return None

    def _names_a_different_booked_time(self, heard: str) -> bool:
        """Return whether the caller named a different time after the visit was booked.

        Args:
            heard: The latest caller utterance.

        Returns:
            True when the utterance names an offered time other than the booked slot.
        """
        chosen = offered_slot_id(heard, self.last_availability)
        booked = self.slots.get("selected_slot_id")
        return bool(chosen and booked and chosen != booked)

    def _reopen_for_new_visit(self, heard: str) -> None:
        """Start a new offer for a clearly requested second visit.

        Args:
            heard: The caller utterance that asked for another visit.

        Returns:
            None. The earlier booking stays recorded and is not offered again
            until a new slot is chosen.
        """
        self.visit_booked = False
        self.offered_slot_ids = ()
        self.last_availability = {}
        self.slots.values.pop("selected_slot_id", None)
        self.slots.values.pop("appointment_time", None)
        self._clear_confirmation()
        self.readback_fingerprint = ""
        trade = trade_from_text(heard)
        if trade:
            self.slots.correct("trade", trade)
            self.slots.correct("problem_summary", heard[:180])
        if self.machine.state is CallState.CLOSE and self.in_area is True:
            self.machine.apply(CallEvent.IN_AREA)
        self.wants_booking = True
        self.booking_closed = False
        _INTENT_LOG.info("receptionist booking new_visit A second visit was requested, so a new offer may start.")

    def _readback_line(self) -> str:
        """Build the booking read-back from the stored details.

        Args:
            None.

        Returns:
            One read-back sentence, or empty when the chosen time is missing.
        """
        when = self.slots.get("appointment_time")
        if not when:
            return ""
        parts = [part for part in (self.slots.get("caller_name"), self.slots.get("callback_phone"), self.slots.get("street_address"), when) if part]
        return f"{', '.join(parts)}. Does that sound right?"

    def _note_trade_strength(self, heard: str) -> None:
        """Remember whether the stored trade came from a weak word cue.

        Args:
            heard: The latest caller utterance.

        Returns:
            None. A quoted trade is not weak.
        """
        if self.trade_from_quote:
            self.trade_weak = False
            return
        spoken = " ".join(self.caller_turns) or heard
        self.trade_weak = bool(self.slots.get("trade")) and trade_cue_is_weak(spoken)

    def _note_slot_choice(self, heard: str) -> None:
        """Record a chosen time only when it matches a slot offered on this call.

        Args:
            heard: The latest caller utterance.

        Returns:
            None. An unmatched time leaves selected_slot_id unchanged.
        """
        if heard:
            self.pending_time_text = heard
        if self.machine.state not in {CallState.OFFER_TIMES, CallState.CONFIRM}:
            return
        if not self.offered_slot_ids:
            return
        choice = match_offered_slot(heard, self.last_availability)
        if choice.status == "slot_ambiguous":
            _INTENT_LOG.info("receptionist choice slot_ambiguous %s", choice.message)
            return
        chosen = choice.slot_id or offered_slot_id(heard, self.last_availability)
        if not chosen:
            return
        previous = self.slots.get("selected_slot_id")
        self.slots.values["selected_slot_id"] = chosen
        if previous != chosen:
            self._clear_confirmation()
            self.readback_fingerprint = ""
        spoken = _spoken_for(self.last_availability, chosen)
        if spoken:
            self.slots.values["appointment_time"] = spoken

    def _rematch_stored_choice(self) -> None:
        """Match a time the caller chose before the offered slots were stored.

        Args:
            None.

        Returns:
            None. The choice is kept only when exactly one offered slot fits.
            A yes still waits for a read-back of that slot.
        """
        heard = self.pending_time_text
        if not heard or not self.offered_slot_ids:
            return
        previous_state = self.machine.state
        if self.machine.state not in {CallState.OFFER_TIMES, CallState.CONFIRM, CallState.COLLECT}:
            return
        choice = match_offered_slot(heard, self.last_availability)
        chosen = choice.slot_id or offered_slot_id(heard, self.last_availability)
        if choice.status == "slot_ambiguous" or not chosen:
            return
        self.slots.values["selected_slot_id"] = chosen
        spoken = _spoken_for(self.last_availability, chosen)
        if spoken:
            self.slots.values["appointment_time"] = spoken
        self._clear_confirmation()
        self.readback_fingerprint = ""
        if self.machine.state is CallState.OFFER_TIMES:
            self.machine.apply(CallEvent.SLOT_SELECTED)
        _INTENT_LOG.info("receptionist choice slot_rematched %s", previous_state.value)

    def apply_accepted_facts(self, facts: AcceptedFacts, heard: str) -> str:
        """Apply model-reported facts that already passed quote and value checks.

        Args:
            facts: Accepted caller facts from the same model turn.
            heard: The latest caller utterance.

        Returns:
            A short ask line when the chosen time is ambiguous, otherwise empty.
            Code still owns the clear yes, the service-area check, and emergencies.
        """
        if self.facts_applied_this_turn or not _has_accepted_facts(facts):
            return ""
        self.facts_applied_this_turn = True
        self._store_accepted_slots(facts)
        if facts.zip_or_area:
            self._resolve_area(None)
        self._apply_reported_visit(facts.visit)
        if facts.time_slot_id and facts.time_slot_id in self.offered_slot_ids:
            self.slots.values["selected_slot_id"] = facts.time_slot_id
            spoken = _spoken_for(self.last_availability, facts.time_slot_id)
            if spoken:
                self.slots.values["appointment_time"] = spoken
        self._advance(heard, False, False, self.in_area, self.wants_booking)
        if facts.ask_time:
            return "Which of those times works for you?"
        return ""

    def _store_accepted_slots(self, facts: AcceptedFacts) -> None:
        """Write accepted name, trade, street, ZIP, and problem onto the call.

        Args:
            facts: Accepted caller facts.

        Returns:
            None. A new street or ZIP replaces the stored value.
        """
        updates = {
            "caller_name": facts.name,
            "trade": facts.trade,
            "street_address": facts.street,
            "zip_or_area": facts.zip_or_area,
            "problem_summary": facts.problem,
            "callback_phone": facts.phone,
        }
        for name, value in updates.items():
            self._store_one_fact(name, value, facts.quote_turns.get(_quote_field(name), -1))

    def _store_one_fact(self, name: str, value: str, turn: int) -> None:
        """Store one accepted fact unless a newer caller turn already set it.

        Args:
            name: The slot name.
            value: The accepted value. Empty values are ignored.
            turn: The caller turn the quote came from, or -1.

        Returns:
            None. A quoted name replaces a pattern guess.
        """
        if not value:
            return
        if name == "street_address":
            value = value.replace('"', "").replace("'", "").strip()
        if turn >= 0 and turn < self.fact_turns.get(name, -1):
            return
        if name == "caller_name" and self.slots.filled(name) and not self.name_from_quote:
            self.slots.correct(name, value)
            self._mark_quoted_source(name)
            self._clear_confirmation()
            self._remember_fact_turn(name, turn)
            return
        self._mark_quoted_source(name)
        if self.slots.filled(name) and self.slots.get(name) != value:
            self.slots.correct(name, value)
            if name in {"callback_phone", "caller_name", "street_address"}:
                self._clear_confirmation()
                self.readback_fingerprint = ""
            self._remember_fact_turn(name, turn)
            return
        self.slots.apply({name: value})
        self._remember_fact_turn(name, turn)

    def _mark_quoted_source(self, name: str) -> None:
        """Record that a quoted fact replaced a pattern guess.

        Args:
            name: The slot name.

        Returns:
            None.
        """
        if name == "caller_name":
            self.name_from_quote = True
        if name == "trade":
            self.trade_from_quote = True
            self.trade_weak = False

    def _remember_fact_turn(self, name: str, turn: int) -> None:
        """Remember which caller turn supplied a stored fact.

        Args:
            name: The slot name.
            turn: The caller turn index, or -1 when unknown.

        Returns:
            None.
        """
        if turn >= 0:
            self.fact_turns[name] = turn

    def _apply_reported_visit(self, visit: str) -> None:
        """Apply a validated visit label. A clear yes is not taken from this label.

        Args:
            visit: yes, no, refuse, callback, quote, person, or empty.

        Returns:
            None. Refusal, callback, quote, and person close booking until a later yes.
        """
        if visit in {"callback", "callback_only"} and self.wants_booking and not _asks_callback(" ".join(self.caller_turns)):
            _INTENT_LOG.info("receptionist intent visit_kept An earlier visit request was kept because the caller did not ask for a callback.")
            return
        if visit in {"refuse", "callback", "quote", "person", "no", "refuses", "callback_only", "quote_only", "cancels"}:
            self.wants_booking = False
            self.booking_closed = True
            _INTENT_LOG.info("receptionist intent booking_closed The reported visit label closed booking.")
            return
        if visit in {"yes", "wants_visit"}:
            self.wants_booking = True
            self.booking_closed = False
            _INTENT_LOG.info("receptionist intent wants_booking The reported visit label asked for a visit.")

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
        tools = () if emergency or self.emergency_active else self._allowed(spec.allowed_tools)
        return TurnDecision(
            state=self.machine.state,
            speak=speak,
            allowed_tools=tools,
            missing_slots=self.slots.missing(spec.required_slots),
            emergency=emergency or self.emergency_active,
            transfer=transfer,
        )


def _has_accepted_facts(facts: AcceptedFacts) -> bool:
    """Return whether any reported fact was accepted.

    Args:
        facts: Accepted caller facts.

    Returns:
        True when at least one field or an ambiguous time ask is present.
    """
    return bool(
        facts.name or facts.trade or facts.visit or facts.time_slot_id or facts.street or facts.zip_or_area or facts.problem or facts.phone or facts.ask_time
    )


def _known_trade_name(value: str) -> str:
    """Return a known trade name from a model job type.

    Args:
        value: The proposed job type or trade.

    Returns:
        hvac, plumbing, electrical, roofing, or pest. Empty when the text is
        not a known trade.
    """
    folded = str(value or "").strip().lower()
    if folded in {"hvac", "plumbing", "electrical", "roofing", "pest"}:
        return folded
    return trade_from_text(value)


def _asks_to_change_visit(text: str) -> bool:
    """Return whether the caller asked to change a visit already booked.

    Args:
        text: The caller utterance.

    Returns:
        True for a move, reschedule, or cancel request that is not a new visit.
    """
    low = str(text or "").lower()
    if _asks_for_another_visit(text):
        return False
    return any(word in low for word in ("move", "moving", "reschedule", "change", "cancel", "push"))


def _asks_for_another_visit(text: str) -> bool:
    """Return whether the caller clearly asked for a second, different visit.

    Args:
        text: The caller utterance.

    Returns:
        True when the caller asks for another visit or names a new problem.
    """
    low = str(text or "").lower()
    if any(phrase in low for phrase in ("another visit", "separate visit", "second visit", "also need")):
        return True
    return bool(trade_from_text(text)) and visit_request(text)


def _asks_callback(text: str) -> bool:
    """Return whether the caller asked for a callback instead of a visit.

    Args:
        text: Caller words from this call.

    Returns:
        True when the caller asked to be called back.
    """
    low = str(text or "").lower()
    return "call me" in low or "call back" in low or "callback" in low


def _quote_field(slot_name: str) -> str:
    """Map a slot name to the reported fact field.

    Args:
        slot_name: The session slot name.

    Returns:
        The fact field whose quote turn is stored.
    """
    return {
        "caller_name": "name",
        "street_address": "street",
        "zip_or_area": "zip",
        "problem_summary": "problem",
        "callback_phone": "phone",
    }.get(slot_name, slot_name)


def _emergency_speak(plan: TransferPlan) -> str:
    """Keep the safety wording first, then the transfer outcome.

    Args:
        plan: The transfer started after the safety line.

    Returns:
        The unchanged safety line alone when the transfer was answered. If nobody
        answered, the callback or follow-up line follows. The hold line is never added.
    """
    if not plan.speak:
        return SAFETY_LINE
    return f"{SAFETY_LINE} {plan.speak}"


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


def _spoken_for(availability: dict, slot_id: str) -> str:
    """Return the spoken time for one offered slot.

    Args:
        availability: The last get_availability result.
        slot_id: The offered slot the caller chose.

    Returns:
        The spoken time, or an empty string when the slot is missing.
    """
    for row in list((availability or {}).get("slots") or []):
        if str(row.get("slot_id") or "") == slot_id:
            return str(row.get("spoken") or "")
    return ""
