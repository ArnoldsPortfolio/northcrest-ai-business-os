"""Model-facing receptionist tools. Calendar implementations stay behind ports."""

from northcrest_ports.voice_cascade import LlmTool

GET_AVAILABILITY = LlmTool(
    name="get_availability",
    description="Fetch open slots for a job type and address. Offer only slots this tool returns, and at most two.",
    parameters={
        "type": "object",
        "properties": {
            "job_type": {"type": "string"},
            "address": {"type": "string"},
            "earliest_date": {"type": "string"},
        },
        "required": ["job_type", "address", "earliest_date"],
        "additionalProperties": False,
    },
)

BOOK_APPOINTMENT = LlmTool(
    name="book_appointment",
    description="Book one offered slot after the caller confirms. Never say booked until this returns confirmed.",
    parameters={
        "type": "object",
        "properties": {
            "slot_id": {"type": "string"},
            "caller_name": {"type": "string"},
            "callback_phone": {"type": "string"},
            "street_address": {"type": "string"},
            "problem": {"type": "string"},
        },
        "required": ["slot_id", "caller_name", "callback_phone", "street_address", "problem"],
        "additionalProperties": False,
    },
)

TRANSFER_TO_HUMAN = LlmTool(
    name="transfer_to_human",
    description="Ask code to transfer this call. Include a short reason and a summary for the human.",
    parameters={
        "type": "object",
        "properties": {"reason": {"type": "string"}, "summary": {"type": "string"}},
        "required": ["reason", "summary"],
        "additionalProperties": False,
    },
)

TAKE_MESSAGE = LlmTool(
    name="take_message",
    description="Save a callback message when a transfer is unanswered or the caller wants a callback.",
    parameters={
        "type": "object",
        "properties": {
            "reason": {"type": "string"},
            "summary": {"type": "string"},
            "callback_number": {"type": "string"},
        },
        "required": ["reason", "summary", "callback_number"],
        "additionalProperties": False,
    },
)

ALL_TOOLS: dict[str, LlmTool] = {tool.name: tool for tool in (GET_AVAILABILITY, BOOK_APPOINTMENT, TRANSFER_TO_HUMAN, TAKE_MESSAGE)}

BOOKING_TOOLS = frozenset({"get_availability", "book_appointment"})


def tools_for(names: tuple[str, ...], *, booking_enabled: bool = False) -> tuple[LlmTool, ...]:
    chosen = []
    for name in names:
        if name in BOOKING_TOOLS and not booking_enabled:
            continue
        if name in ALL_TOOLS:
            chosen.append(ALL_TOOLS[name])
    return tuple(chosen)
