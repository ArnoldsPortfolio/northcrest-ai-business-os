"""Redact phone numbers and street addresses before text is sent to the grading model."""

from __future__ import annotations

import re

from northcrest_sales.receptionist.after_call.types import CalledTool, CallTurnRecord, NamedText, ToolResultFacts

_PHONE = re.compile(r"\b(?:\+?1[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)\d{3}[-.\s]?\d{4}\b")
_ADDRESS = re.compile(
    r"\b\d{1,5}\s+[A-Za-z0-9.'-]+(?:\s+[A-Za-z0-9.'-]+){0,4}\s+"
    r"(?:Street|St|Avenue|Ave|Road|Rd|Drive|Dr|Lane|Ln|Boulevard|Blvd|Way|Court|Ct)\b",
    re.I,
)
_PHONE_TOKEN = "[PHONE]"
_ADDRESS_TOKEN = "[ADDRESS]"


def redact_phone_numbers_and_street_addresses(text: str) -> str:
    """Replace phone numbers and street addresses with stable tokens.

    Args:
        text: Caller, reply, or argument text that may contain private details.

    Returns:
        The same text with phones and street addresses replaced.
    """

    without_phones = _PHONE.sub(_PHONE_TOKEN, str(text or ""))
    return _ADDRESS.sub(_ADDRESS_TOKEN, without_phones)


def redact_turn_for_model(turn: CallTurnRecord) -> CallTurnRecord:
    """Copy one turn with phones and street addresses redacted.

    Args:
        turn: The original finished-call turn.

    Returns:
        A turn safe to send to the grading model.
    """

    return CallTurnRecord(
        turn_index=turn.turn_index,
        caller_text=redact_phone_numbers_and_street_addresses(turn.caller_text),
        state=turn.state,
        allowed_tools=turn.allowed_tools,
        called_tool=_redact_called_tool(turn.called_tool),
        tool_result=_redact_tool_result(turn.tool_result),
        reply_text=redact_phone_numbers_and_street_addresses(turn.reply_text),
        caller_confirmed=turn.caller_confirmed,
    )


def _redact_called_tool(called_tool: CalledTool | None) -> CalledTool | None:
    """Redact argument values on a called tool.

    Args:
        called_tool: The tool that was called, or none.

    Returns:
        The same tool with redacted argument values, or none.
    """

    if called_tool is None:
        return None
    arguments = tuple(NamedText(name=item.name, value=redact_phone_numbers_and_street_addresses(item.value)) for item in called_tool.arguments)
    return CalledTool(name=called_tool.name, arguments=arguments)


def _redact_tool_result(tool_result: ToolResultFacts | None) -> ToolResultFacts | None:
    """Redact private details in a tool result summary.

    Args:
        tool_result: Facts the tool returned, or none.

    Returns:
        The same facts with a redacted summary, or none.
    """

    if tool_result is None:
        return None
    return ToolResultFacts(
        ok=tool_result.ok,
        status=tool_result.status,
        confirmed=tool_result.confirmed,
        booked=tool_result.booked,
        price=tool_result.price,
        arrival=tool_result.arrival,
        in_area=tool_result.in_area,
        summary=redact_phone_numbers_and_street_addresses(tool_result.summary),
    )
