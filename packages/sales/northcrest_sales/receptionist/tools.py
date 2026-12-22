"""Caller-safe tool schemas. Execution stays outside this module."""

from northcrest_ports.voice_cascade import LlmTool

SEARCH_KNOWLEDGE = LlmTool(
    name="search_knowledge",
    description="Look up a company fact the caller asked. Do not use this for booking or prices.",
    parameters={
        "type": "object",
        "properties": {"query": {"type": "string"}},
        "required": ["query"],
        "additionalProperties": False,
    },
)

CHECK_SERVICE_AREA = LlmTool(
    name="check_service_area",
    description="Ask code whether this ZIP or area is in the company's service area.",
    parameters={
        "type": "object",
        "properties": {"zip_or_area": {"type": "string"}},
        "required": ["zip_or_area"],
        "additionalProperties": False,
    },
)

CHECK_SLOTS = LlmTool(
    name="check_slots",
    description="Fetch real open appointment times. Offer only times this tool returns.",
    parameters={
        "type": "object",
        "properties": {"day_hint": {"type": "string"}},
        "required": [],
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
            "problem_summary": {"type": "string"},
        },
        "required": ["slot_id", "caller_name", "problem_summary"],
        "additionalProperties": False,
    },
)

CAPTURE_LEAD = LlmTool(
    name="capture_lead",
    description="Save the collected caller details as a lead or callback.",
    parameters={
        "type": "object",
        "properties": {
            "caller_name": {"type": "string"},
            "callback_phone": {"type": "string"},
            "problem_summary": {"type": "string"},
        },
        "required": ["caller_name", "problem_summary"],
        "additionalProperties": False,
    },
)

TRANSFER_CALL = LlmTool(
    name="transfer_call",
    description="Ask code to transfer this call to the company's saved number.",
    parameters={"type": "object", "properties": {}, "required": [], "additionalProperties": False},
)

TRIGGER_EMERGENCY = LlmTool(
    name="trigger_emergency_alert",
    description="Ask code to alert the on-call human about an emergency.",
    parameters={"type": "object", "properties": {}, "required": [], "additionalProperties": False},
)

ALL_TOOLS: dict[str, LlmTool] = {
    tool.name: tool
    for tool in (
        SEARCH_KNOWLEDGE,
        CHECK_SERVICE_AREA,
        CHECK_SLOTS,
        BOOK_APPOINTMENT,
        CAPTURE_LEAD,
        TRANSFER_CALL,
        TRIGGER_EMERGENCY,
    )
}


def tools_for(names: tuple[str, ...]) -> tuple[LlmTool, ...]:
    return tuple(ALL_TOOLS[name] for name in names if name in ALL_TOOLS)
