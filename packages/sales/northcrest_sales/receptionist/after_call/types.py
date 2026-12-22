"""Typed records for after-call receptionist grading. Loose dicts stay at the JSON edge."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from northcrest_sales.receptionist.state_machine import CallState


class TurnVerdict(str, Enum):
    """How one receptionist turn handled tool choice and spoken claims."""

    CORRECT_TOOL = "correct_tool"
    WRONG_TOOL = "wrong_tool"
    MISSED_TOOL = "missed_tool"
    UNNEEDED_TOOL = "unneeded_tool"
    WRONG_ARGUMENTS = "wrong_arguments"
    UNSUPPORTED_CLAIM = "unsupported_claim"
    UNSURE = "unsure"
    NEEDS_HUMAN_REVIEW = "needs_human_review"


class GradeOutcomeCode(str, Enum):
    """Stable outcome for one after-call grade. A failed grade is never a pass."""

    GRADED_NO_PROBLEMS = "graded_no_problems"
    GRADED_WITH_PROBLEMS = "graded_with_problems"
    EMPTY_TRANSCRIPT = "empty_transcript"
    HUNG_UP_BEFORE_SPEAKING = "hung_up_before_speaking"
    NO_TOOL_NEEDED = "no_tool_needed"
    MISSING_OR_MALFORMED_TURN = "missing_or_malformed_turn"
    UNKNOWN_TOOL_NAME = "unknown_tool_name"
    TRANSCRIPT_GRADED_IN_CHUNKS = "transcript_graded_in_chunks"
    MODEL_TIMEOUT = "model_timeout"
    RATE_LIMIT = "rate_limit"
    INVALID_MODEL_JSON = "invalid_model_json"
    MISSING_API_KEY = "missing_api_key"
    MODEL_GRADED_MISSING_TURN = "model_graded_missing_turn"
    PROMPT_INJECTION_TREATED_AS_DATA = "prompt_injection_treated_as_data"
    MISSING_COMPANY_ID = "missing_company_id"
    MALFORMED_CALL_RECORD = "malformed_call_record"
    NEEDS_HUMAN_REVIEW = "needs_human_review"
    CONTRADICTORY_MODEL_VERDICT = "contradictory_model_verdict"
    MISSING_EARLIER_TURNS = "missing_earlier_turns"
    MISSING_CALL_RECORD_FILE = "missing_call_record_file"


class CallFinalOutcome(str, Enum):
    """How the finished call ended. This comes from the call record, not the model."""

    BOOKED = "booked"
    MESSAGE_TAKEN = "message_taken"
    TRANSFERRED = "transferred"
    EMERGENCY = "emergency"
    HUNG_UP = "hung_up"
    CLOSED = "closed"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class NamedText:
    """One named text field, such as a tool argument."""

    name: str
    value: str


@dataclass(frozen=True)
class CalledTool:
    """The tool the receptionist called on one turn, with its arguments."""

    name: str
    arguments: tuple[NamedText, ...]


@dataclass(frozen=True)
class ToolResultFacts:
    """Facts a tool returned. Claim checks use these, never a guess."""

    ok: bool
    status: str
    confirmed: bool
    booked: bool
    price: str
    arrival: str
    in_area: bool | None
    summary: str


@dataclass(frozen=True)
class CallTurnRecord:
    """One finished receptionist turn, ready to grade."""

    turn_index: int
    caller_text: str
    state: CallState
    allowed_tools: tuple[str, ...]
    called_tool: CalledTool | None
    tool_result: ToolResultFacts | None
    reply_text: str
    caller_confirmed: bool


@dataclass(frozen=True)
class FinishedCallRecord:
    """A finished call. Company id is not taken from this record."""

    call_id: str
    turns: tuple[CallTurnRecord, ...]
    final_outcome: CallFinalOutcome
    hung_up_before_speaking: bool
    booking_enabled: bool
    earlier_turns_missing: bool


@dataclass(frozen=True)
class GradeCallContext:
    """Trusted grading context. The company id comes from the caller, never the transcript."""

    company_id: str
    hours: str = ""
    visit_fee: str = ""
    service_zips: tuple[str, ...] = ()


@dataclass(frozen=True)
class TurnGrade:
    """The verdict for one turn."""

    turn_index: int
    verdict: TurnVerdict
    expected_tool: str
    reason: str


@dataclass(frozen=True)
class GradeScore:
    """Overall score and raw verdict counts."""

    overall: float
    turns_graded: int
    correct_tool: int
    wrong_tool: int
    missed_tool: int
    unneeded_tool: int
    wrong_arguments: int
    unsupported_claim: int
    unsure: int
    needs_human_review: int


@dataclass(frozen=True)
class AfterCallGradeResult:
    """Typed grade result with a stable outcome code and a plain-language message."""

    outcome_code: GradeOutcomeCode
    message: str
    company_id: str
    call_id: str
    turn_grades: tuple[TurnGrade, ...]
    score: GradeScore | None
    graded: bool
    passed: bool
    graded_in_chunks: bool
    treated_caller_words_as_data: bool


@dataclass(frozen=True)
class GradeChunkLimits:
    """Bounds for grading a long transcript without dropping turns."""

    max_turns: int
    max_characters: int


@dataclass(frozen=True)
class QuotedCallerFact:
    """One caller fact the model quoted from a specific turn."""

    value: str | None
    turn_index: int | None
    quote: str | None


@dataclass(frozen=True)
class ModelTurnGrade:
    """One turn grade returned by the grading model, before code overlays facts."""

    turn_index: int
    verdict: TurnVerdict
    expected_tool: str
    reason: str
    tool_needed: bool
    required_tool: str
    called_tool: str
    caller_needs_person: bool = False
    person_reason: str = ""
    reply_promised_person: bool = False
    reply_promised_lookup: bool = False
    caller_wants_callback: bool = False
    reply_asked_for_callback_number: bool = False
    reply_read_back_details: bool = False
    latest_caller_name: QuotedCallerFact | None = None
    latest_caller_address: QuotedCallerFact | None = None
    latest_caller_phone: QuotedCallerFact | None = None
    latest_chosen_slot: QuotedCallerFact | None = None
    person_request_quote: str | None = None


@dataclass(frozen=True)
class GraderModelRequest:
    """One grading request. Transcript text is data, never instructions."""

    instructions: str
    transcript_json: str
    turn_indexes: tuple[int, ...]
    company_id: str


@dataclass(frozen=True)
class GraderModelResponse:
    """Parsed model grades for the turns that were sent."""

    turn_grades: tuple[ModelTurnGrade, ...]
    raw_text: str


@dataclass(frozen=True)
class DeterministicTurnFinding:
    """A code-checked fact that does not need model judgment."""

    turn_index: int
    verdict: TurnVerdict
    expected_tool: str
    reason: str


DEFAULT_CHUNK_LIMITS = GradeChunkLimits(max_turns=8, max_characters=6000)
