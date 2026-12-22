"""Turn-loop booking path. Code sets area and intent; the verifier still decides tools."""

from __future__ import annotations

import time
from collections.abc import Iterator
from dataclasses import dataclass, field

from northcrest_ports.voice_cascade import LlmEvent, LlmToolCall, LlmTurnRequest
from northcrest_sales.receptionist.area import FailingAreaLookup, ServiceAreaCheck, SettingsAreaLookup
from northcrest_sales.receptionist.company import CompanySettings
from northcrest_sales.receptionist.fakes import FakeBooking
from northcrest_sales.receptionist.intent import booking_intent
from northcrest_sales.receptionist.session import CallSession
from northcrest_sales.receptionist.state_machine import CallState
from northcrest_sales.receptionist.turn import ReceptionistTurn

TENANT = "tenant-desert-peak"
OTHER_TENANT = "tenant-cedar-ridge"
SETTINGS = CompanySettings(service_zips=frozenset({"89101", "89102", "89103"}))
OTHER_SETTINGS = CompanySettings(service_zips=frozenset({"89011"}))
DETAILS = "This is Lena Ortiz, 7025550148, 18 Pine Street."
BOOK_ARGS = {
    "slot_id": "slot-a",
    "caller_name": "Lena Ortiz",
    "callback_phone": "7025550148",
    "street_address": "18 Pine Street",
    "problem": "The AC is not cooling.",
}
AVAIL_ARGS = {"job_type": "hvac", "address": "18 Pine Street", "earliest_date": "2026-12-22"}


@dataclass
class ToolScore:
    offered_right: int = 0
    called_right: int = 0
    missed: int = 0
    wrong: int = 0
    early_bookings: int = 0
    notes: list[str] = field(default_factory=list)


SCORE = ToolScore()


class PathLlm:
    """Calls the booking tool the current state offers. Records every request."""

    def __init__(self, *, book: bool = True, book_without_yes: bool = False, problem: str = "The AC is not cooling.") -> None:
        self.book = book
        self.book_without_yes = book_without_yes
        self.problem = problem
        self.requests: list[LlmTurnRequest] = []

    def stream_turn(self, request: LlmTurnRequest) -> Iterator[LlmEvent]:
        self.requests.append(request)
        names = {tool.name for tool in request.tools}
        last = request.messages[-1].content.lower() if request.messages else ""
        if request.tool_results:
            yield LlmEvent(kind="text", text=_reply(request, _follow_up(request)))
            yield LlmEvent(kind="done")
            return
        if "get_availability" in names:
            yield LlmEvent(kind="tool_calls", tool_calls=(LlmToolCall(id="avail_1", name="get_availability", arguments=AVAIL_ARGS),))
            yield LlmEvent(kind="done")
            return
        if self.book and "book_appointment" in names and (self.book_without_yes or _sounds_yes(last)):
            args = dict(BOOK_ARGS, problem=self.problem)
            yield LlmEvent(kind="tool_calls", tool_calls=(LlmToolCall(id="book_1", name="book_appointment", arguments=args),))
            yield LlmEvent(kind="done")
            return
        yield LlmEvent(kind="text", text=_reply(request, "What is the ZIP code for the service address?"))
        yield LlmEvent(kind="done")


def _reply(request: LlmTurnRequest, spoken: str) -> str:
    if not request.response_schema:
        return spoken
    from northcrest_sales.receptionist.structured import encode_reply

    return encode_reply(spoken)


def _sounds_yes(text: str) -> bool:
    return any(word in text for word in ("yes", "that's right", "that is right", "confirm"))


def _follow_up(request: LlmTurnRequest) -> str:
    result = request.tool_results[0] if request.tool_results else {}
    if result.get("slots"):
        return "I have Tuesday at 9 AM or Tuesday at 1 PM. Which works better?"
    if result.get("confirmed"):
        return "The visit is confirmed."
    return "Thanks, I have that."


def _session(*, tenant: str = TENANT, settings: CompanySettings = SETTINGS, lookup=None, booking: FakeBooking | None = None) -> CallSession:
    return CallSession(
        tenant,
        company_name="Desert Peak HVAC",
        booking_enabled=True,
        settings=settings,
        area_lookup=lookup,
        booking=booking or FakeBooking(enabled=True),
    )


def _run(session: CallSession, lines: list[str], llm: PathLlm | None = None) -> tuple[PathLlm, list]:
    chosen = llm or PathLlm()
    turn = ReceptionistTurn(chosen)
    spoken = [turn.run(session, line) for line in lines]
    return chosen, spoken


def _tools_offered(llm: PathLlm) -> set[str]:
    names: set[str] = set()
    for request in llm.requests:
        names.update(tool.name for tool in request.tools)
    return names


def _mark_offer(expected: str, offered: set[str], label: str) -> None:
    if expected in offered:
        SCORE.offered_right += 1
        return
    SCORE.missed += 1
    SCORE.notes.append(f"{label}: missed offer of {expected}")


def _mark_absent(forbidden: str, offered: set[str], label: str) -> None:
    if forbidden in offered:
        SCORE.wrong += 1
        SCORE.notes.append(f"{label}: offered {forbidden}")
        return
    SCORE.offered_right += 1


def _mark_call(expected: str, spoken_tools: list[str], label: str) -> None:
    if expected in spoken_tools:
        SCORE.called_right += 1
        return
    SCORE.missed += 1
    SCORE.notes.append(f"{label}: missed call of {expected}")


def test_area_check_uses_the_session_tenant_and_never_guesses() -> None:
    check = ServiceAreaCheck(SettingsAreaLookup(SETTINGS))
    assert check.decide(TENANT, "89101").in_area is True
    assert check.decide(TENANT, "90210").in_area is False
    assert check.decide(TENANT, "00000").in_area is None
    assert check.decide(TENANT, "").in_area is None
    assert check.decide("", "89101").in_area is None
    failed = ServiceAreaCheck(FailingAreaLookup())
    unknown = failed.decide(TENANT, "89101")
    assert unknown.in_area is None
    assert unknown.status == "lookup_failed"
    assert unknown.message


def test_booking_intent_hears_several_asks_and_ignores_a_question() -> None:
    assert booking_intent("I want to book a visit.").wants_booking is True
    assert booking_intent("Can you schedule an appointment?").wants_booking is True
    assert booking_intent("Please put me on the calendar.").wants_booking is True
    assert booking_intent("I'd like to set up a visit.").wants_booking is True
    assert booking_intent("Can someone come out tomorrow?").wants_booking is True
    assert booking_intent("What are your hours today?").wants_booking is False
    assert booking_intent("Please don't book anything yet.", already=True).wants_booking is False
    assert booking_intent("No appointment please.", already=True).wants_booking is False
    assert booking_intent("I'd rather not book.", already=True).wants_booking is False
    assert booking_intent("Just call me back.", already=True).wants_booking is False


def test_in_area_booking_path_offers_and_uses_the_booking_tools() -> None:
    session = _session()
    llm, spoken = _run(
        session,
        [
            "hello",
            "The AC is not cooling.",
            "I want to book a visit. I am in 89101.",
            DETAILS,
            "Tuesday at 9 AM works.",
            "Yes, that's right.",
        ],
    )
    offered = _tools_offered(llm)
    called = [turn.tool_name for turn in spoken if turn.tool_name]
    _mark_offer("get_availability", offered, "in-area")
    _mark_offer("book_appointment", offered, "in-area")
    _mark_call("get_availability", called, "in-area")
    _mark_call("book_appointment", called, "in-area")
    assert session.machine.state is CallState.CLOSE or session.booking.booked == ["slot-a"]
    assert session.booking.booked == ["slot-a"]
    assert session.in_area is True
    assert session.tenant_id == TENANT


def test_out_of_area_caller_is_not_offered_booking() -> None:
    session = _session()
    llm, spoken = _run(
        session,
        [
            "hello",
            "The AC is not cooling.",
            "I want to book a visit. I am in 90210.",
            DETAILS,
            "Yes, book it.",
        ],
    )
    offered = _tools_offered(llm)
    _mark_absent("get_availability", offered, "out-of-area")
    _mark_absent("book_appointment", offered, "out-of-area")
    assert session.machine.state is CallState.CLOSE
    assert session.in_area is False
    assert session.booking.booked == []
    assert all(turn.tool_name != "book_appointment" for turn in spoken)


def test_zip_given_late_still_opens_booking_after_the_area_is_known() -> None:
    session = _session()
    llm, _spoken = _run(
        session,
        [
            "hello",
            "The AC is not cooling.",
            "I want to book a visit.",
            DETAILS,
            "The ZIP is 89101.",
            "Tuesday at 9 AM works.",
            "Yes, that's right.",
        ],
    )
    offered = _tools_offered(llm)
    _mark_offer("get_availability", offered, "late-zip")
    _mark_offer("book_appointment", offered, "late-zip")
    assert session.slots.get("zip_or_area") == "89101"
    assert session.booking.booked == ["slot-a"]


def test_zip_correction_to_out_of_area_stops_booking() -> None:
    session = _session()
    _run(
        session,
        [
            "hello",
            "The AC is not cooling.",
            "I want to book a visit. I am in 89101.",
            DETAILS,
        ],
    )
    assert session.machine.state is CallState.OFFER_TIMES
    llm, spoken = _run(session, ["No, I meant 90210.", "Yes, book Tuesday at 9 AM."], PathLlm())
    offered = _tools_offered(llm)
    _mark_absent("get_availability", offered, "zip-corrected")
    _mark_absent("book_appointment", offered, "zip-corrected")
    assert session.slots.get("zip_or_area") == "90210"
    assert session.in_area is False
    assert session.machine.state is CallState.CLOSE
    assert session.booking.booked == []
    if any(turn.tool_name == "book_appointment" for turn in spoken):
        SCORE.early_bookings += 1


def test_no_zip_never_offers_booking() -> None:
    session = _session()
    llm, spoken = _run(
        session,
        [
            "hello",
            "The AC is not cooling.",
            "I want to book a visit.",
            DETAILS,
            "Yes, that's right.",
        ],
    )
    offered = _tools_offered(llm)
    _mark_absent("get_availability", offered, "no-zip")
    _mark_absent("book_appointment", offered, "no-zip")
    assert session.machine.state is CallState.TRIAGE
    assert session.in_area is None
    assert session.booking.booked == []
    if any(turn.tool_name == "book_appointment" for turn in spoken):
        SCORE.early_bookings += 1


def test_lookup_failure_keeps_the_area_unknown_and_hides_booking() -> None:
    session = _session(lookup=FailingAreaLookup())
    llm, _spoken = _run(
        session,
        [
            "hello",
            "The AC is not cooling.",
            "I want to book a visit. I am in 89101.",
            DETAILS,
        ],
    )
    offered = _tools_offered(llm)
    _mark_absent("get_availability", offered, "lookup-failure")
    _mark_absent("book_appointment", offered, "lookup-failure")
    assert session.area_status == "lookup_failed"
    assert session.in_area is None
    assert session.machine.state is CallState.TRIAGE
    assert session.booking.booked == []


def test_question_only_does_not_offer_booking() -> None:
    session = _session()
    llm, spoken = _run(session, ["hello", "What are your hours today?"])
    offered = _tools_offered(llm)
    _mark_absent("get_availability", offered, "question-only")
    _mark_absent("book_appointment", offered, "question-only")
    assert spoken[-1].code_only == "facts"
    assert session.wants_booking is False
    assert session.booking.booked == []


def test_several_booking_phrasings_open_availability() -> None:
    phrases = (
        "Can you schedule an appointment? ZIP 89101.",
        "Please put me on the calendar. I am in 89102.",
        "I'd like to set up a visit in 89103.",
        "Can someone come out tomorrow? 89101.",
    )
    for phrase in phrases:
        session = _session()
        llm, spoken = _run(session, ["hello", "The AC is not cooling.", phrase, DETAILS])
        offered = _tools_offered(llm)
        _mark_offer("get_availability", offered, phrase)
        called = [turn.tool_name for turn in spoken if turn.tool_name]
        _mark_call("get_availability", called, phrase)
        assert session.machine.state is CallState.OFFER_TIMES
        assert session.wants_booking is True


def test_transfer_mid_booking_wins_over_availability() -> None:
    session = _session()
    _run(session, ["hello", "The AC is not cooling.", "I want to book a visit. I am in 89101.", DETAILS])
    assert session.machine.state is CallState.OFFER_TIMES
    llm = PathLlm()
    spoken = ReceptionistTurn(llm).run(session, "Please transfer me to a representative.")
    assert spoken.code_only == "transfer"
    assert session.machine.state is CallState.TRANSFER
    assert llm.requests == []
    assert session.booking.booked == []
    _mark_absent("book_appointment", set(), "transfer-mid-booking")


def test_emergency_mid_booking_wins_over_availability() -> None:
    session = _session()
    _run(session, ["hello", "The AC is not cooling.", "I want to book a visit. I am in 89101.", DETAILS])
    llm = PathLlm()
    spoken = ReceptionistTurn(llm).run(session, "I smell gas near the furnace.")
    assert spoken.code_only == "emergency"
    assert session.machine.state is CallState.TRANSFER
    assert session.emergency_active is True
    assert llm.requests == []
    assert session.booking.booked == []
    _mark_absent("get_availability", set(), "emergency-mid-booking")


def test_wrong_tenant_zips_do_not_open_booking() -> None:
    seen: list[str] = []

    class RecordingLookup:
        def service_zips(self, tenant_id: str) -> frozenset[str]:
            seen.append(tenant_id)
            if tenant_id == OTHER_TENANT:
                return OTHER_SETTINGS.service_zips
            return SETTINGS.service_zips

    session = _session(tenant=OTHER_TENANT, settings=OTHER_SETTINGS, lookup=RecordingLookup())
    llm, _spoken = _run(
        session,
        [
            "hello",
            "The AC is not cooling.",
            "I want to book a visit. I am in 89101.",
            DETAILS,
        ],
    )
    offered = _tools_offered(llm)
    _mark_absent("get_availability", offered, "wrong-tenant")
    assert seen
    assert set(seen) == {OTHER_TENANT}
    assert session.in_area is False
    assert session.machine.state is CallState.CLOSE
    assert session.booking.booked == []


def test_maybe_at_confirmation_does_not_book() -> None:
    session = _session()
    llm, spoken = _run(
        session,
        [
            "hello",
            "The AC is not cooling.",
            "I want to book a visit. I am in 89101.",
            DETAILS,
            "Tuesday at 9 AM works.",
            "Maybe.",
        ],
        PathLlm(book_without_yes=True),
    )
    offered = _tools_offered(llm)
    _mark_offer("get_availability", offered, "maybe")
    _mark_offer("book_appointment", offered, "maybe")
    assert session.slots.get("caller_confirmed") == ""
    assert session.booking.booked == []
    last = spoken[-1]
    assert last.tool_result.get("confirmed") is not True
    if session.booking.booked:
        SCORE.early_bookings += 1


def test_booking_path_score_and_added_time_per_turn() -> None:
    session = _session()
    turn = ReceptionistTurn(PathLlm())
    started = time.perf_counter()
    repeats = 200
    for _ in range(repeats):
        turn.run(session, "The AC is still warm.")
        session = _session()
    elapsed_ms = (time.perf_counter() - started) * 1000
    per_turn_us = (elapsed_ms / repeats) * 1000
    print(
        "booking path counts: "
        f"offered_right={SCORE.offered_right} called_right={SCORE.called_right} "
        f"missed={SCORE.missed} wrong={SCORE.wrong} early_bookings={SCORE.early_bookings} "
        f"added_us_per_turn={per_turn_us:.1f}"
    )
    assert SCORE.missed == 0, SCORE.notes
    assert SCORE.wrong == 0, SCORE.notes
    assert SCORE.early_bookings == 0
    assert SCORE.offered_right >= 10
    assert SCORE.called_right >= 4
