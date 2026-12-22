"""Strict same-call reply object. Only the spoken field may reach the voice."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field

_LOG = logging.getLogger("northcrest.receptionist.structured")

PERSON_REASONS = (
    "none",
    "person",
    "price_quote",
    "complaint",
    "billing",
    "refund",
    "warranty",
    "job_status",
    "diagnosis",
)
VISIT_INTENTS = ("wants_visit", "refuses", "callback_only", "quote_only", "cancels", "none")
TRADES = ("hvac", "plumbing", "electrical", "roofing", "pest", "")

# Property order is the generation order. The person label comes first, then the
# spoken reply, then the facts, so the first spoken words are not held for facts.
REPLY_FIELDS = (
    "person_reason",
    "person_summary",
    "spoken",
    "visit",
    "visit_quote",
    "name",
    "name_quote",
    "phone",
    "phone_quote",
    "trade",
    "trade_quote",
    "time",
    "time_quote",
    "street",
    "street_quote",
    "zip",
    "zip_quote",
    "problem",
    "problem_quote",
)

STRUCTURED_INSTRUCTION = (
    "Return one JSON object and nothing else. "
    "person_reason is one of none, person, price_quote, complaint, billing, refund, warranty, "
    "job_status, diagnosis, and person_summary is a short summary. "
    "none means no person is needed. Code reads yes or no from that reason. "
    "Use none for ordinary turns: asking a technician, plumber, or someone to come out; "
    "booking, moving, or cancelling a visit; the visit or service-call fee, payment methods, "
    "financing, licensing, or insurance; a callback or leaving a note; and saying what they "
    "are not calling about. A quote is the price of a specific repair or installation. "
    "Use diagnosis when the caller asks why something is happening or what is wrong. "
    "Describing a problem while asking for a visit is none. "
    "spoken is the only text the caller may hear. "
    "visit is wants_visit, refuses, callback_only, quote_only, cancels, or none. "
    "Report a fact only when it is new or changed on this call, and copy the caller's exact words into its quote. "
    "Leave every other fact field null. trade is hvac, plumbing, electrical, roofing, pest, or null."
)

SAFE_REPLY = "Sorry, I missed that. Could you say that again?"

OPERATOR_MESSAGES = {
    "structured_missing": "The model reply was not the structured object, so nothing was spoken.",
    "structured_invalid": "The model reply did not match the structured object, so nothing was spoken.",
    "structured_accepted": "The structured reply was read. Only the spoken field may be voiced.",
}


def reply_schema() -> dict:
    """Return the strict JSON schema for one receptionist reply.

    Args:
        None.

    Returns:
        A schema object with every field required and no extra properties.
    """
    properties: dict[str, dict] = {
        "person_reason": {"type": "string", "enum": list(PERSON_REASONS)},
        "person_summary": {"type": ["string", "null"]},
        "spoken": {"type": "string"},
        "visit": {"type": ["string", "null"], "enum": [*VISIT_INTENTS, None]},
        "trade": {"type": ["string", "null"], "enum": [*TRADES, None]},
    }
    for name in REPLY_FIELDS:
        properties.setdefault(name, {"type": ["string", "null"]})
    return {
        "type": "object",
        "properties": {name: properties[name] for name in REPLY_FIELDS},
        "required": list(REPLY_FIELDS),
        "additionalProperties": False,
    }


def response_format() -> dict:
    """Return the Chat Completions strict json_schema response format.

    Args:
        None.

    Returns:
        The response_format object sent with the same call as tools and streaming.
    """
    return {
        "type": "json_schema",
        "json_schema": {"name": "receptionist_reply", "strict": True, "schema": reply_schema()},
    }


def empty_reply(**overrides: str) -> dict[str, str]:
    """Build a complete reply object with empty facts.

    Args:
        overrides: Field values to set, including spoken.

    Returns:
        A dict with every schema field present.
    """
    row = {name: "" for name in REPLY_FIELDS}
    row["person_reason"] = "none"
    row["visit"] = "none"
    row.update({key: str(value) for key, value in overrides.items() if key in row})
    return row


def encode_reply(spoken: str, **facts: str) -> str:
    """Encode a spoken reply as the structured object.

    Args:
        spoken: The only text the caller may hear.
        facts: Optional fact and quote fields.

    Returns:
        JSON text for the reply object.
    """
    return json.dumps(empty_reply(spoken=spoken, **facts), separators=(",", ":"))


@dataclass
class StructuredReply:
    """Parsed reply. Invalid replies carry no spoken text."""

    valid: bool
    spoken: str = ""
    person_reason: str = "none"
    person_summary: str = ""
    fields: dict[str, str] = field(default_factory=dict)
    message: str = ""
    label_valid: bool = True

    @property
    def needs_person(self) -> bool:
        """Return whether the label says a person is needed.

        Args:
            None.

        Returns:
            True when the reason is valid and is not none.
        """
        return self.valid and self.person_reason in PERSON_REASONS and self.person_reason != "none"


def parse_reply(raw: str) -> StructuredReply:
    """Parse one structured model reply.

    Args:
        raw: The full model content. Tool-call turns may pass an empty string.

    Returns:
        The parsed reply. A missing or invalid object is not speakable.
    """
    text = str(raw or "").strip()
    if not text:
        _LOG.info("receptionist structured structured_missing %s", OPERATOR_MESSAGES["structured_missing"])
        return StructuredReply(False, message=OPERATOR_MESSAGES["structured_missing"])
    payload = _first_object(text)
    if payload is None:
        _LOG.info("receptionist structured structured_invalid %s", OPERATOR_MESSAGES["structured_invalid"])
        return StructuredReply(False, message=OPERATOR_MESSAGES["structured_invalid"])
    if any(name not in payload for name in REPLY_FIELDS):
        _LOG.info("receptionist structured structured_invalid %s", OPERATOR_MESSAGES["structured_invalid"])
        return StructuredReply(False, message=OPERATOR_MESSAGES["structured_invalid"])
    reason = str(payload.get("person_reason") or "")
    visit = str(payload.get("visit") or "none")
    if visit not in VISIT_INTENTS:
        _LOG.info("receptionist structured structured_invalid %s", OPERATOR_MESSAGES["structured_invalid"])
        return StructuredReply(False, message=OPERATOR_MESSAGES["structured_invalid"])
    fields = {name: "" if payload.get(name) is None else str(payload.get(name) or "") for name in REPLY_FIELDS}
    label_valid = reason in PERSON_REASONS
    if not label_valid:
        _LOG.info("receptionist structured structured_label_invalid The person label was missing or invalid and was ignored.")
    _LOG.info("receptionist structured structured_accepted %s", OPERATOR_MESSAGES["structured_accepted"])
    return StructuredReply(
        True,
        spoken=fields["spoken"],
        person_reason=reason if label_valid else "none",
        person_summary=fields["person_summary"],
        fields=fields,
        message=OPERATOR_MESSAGES["structured_accepted"],
        label_valid=label_valid,
    )


class SpokenFieldStream:
    """Emit decoded characters from the spoken field as the JSON arrives."""

    def __init__(self) -> None:
        self._raw = ""
        self._emitted = 0

    def feed(self, chunk: str) -> str:
        """Add the next JSON piece and return newly decoded spoken text.

        Args:
            chunk: The next content piece from the model stream.

        Returns:
            Newly decoded spoken characters. Empty when the spoken field has
            not started, or when the piece is not part of that field.
        """
        self._raw += str(chunk or "")
        spoken = _spoken_prefix(self._raw)
        fresh = spoken[self._emitted :]
        self._emitted = len(spoken)
        return fresh

    def finish(self) -> StructuredReply:
        """Finish the stream and parse the full object.

        Args:
            None.

        Returns:
            The parsed reply. Call this even when speech was interrupted.
        """
        return parse_reply(self._raw)


def _first_object(text: str) -> dict | None:
    """Return the first complete JSON object in the model text.

    Args:
        text: The full model content, which may repeat the object.

    Returns:
        The first object, or None when none parses.
    """
    start = text.find("{")
    if start < 0:
        return None
    end = _object_end(text, start)
    if end < 0:
        return None
    try:
        payload = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def _object_end(text: str, start: int) -> int:
    """Find the closing brace of the object that starts at start.

    Args:
        text: Model content.
        start: Index of the opening brace.

    Returns:
        The closing index, or -1 when the object is incomplete.
    """
    depth = 0
    in_string = False
    escape = False
    for index in range(start, len(text)):
        char = text[index]
        in_string, escape, closed = _scan_char(char, in_string, escape)
        if closed:
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return index
    return -1


def _scan_char(char: str, in_string: bool, escape: bool) -> tuple[bool, bool, bool]:
    """Track whether the scan is inside a JSON string.

    Args:
        char: The current character.
        in_string: Whether the scan is inside a string.
        escape: Whether the previous character was a backslash.

    Returns:
        Updated string flag, escape flag, and whether this character was consumed by the string.
    """
    if not in_string:
        return char == '"', False, char == '"'
    if escape:
        return True, False, True
    if char == "\\":
        return True, True, True
    if char == '"':
        return False, False, True
    return True, False, True


def _spoken_prefix(raw: str) -> str:
    """Decode the spoken string so far, including a partial value.

    Args:
        raw: JSON text received so far.

    Returns:
        The decoded spoken prefix. Empty when the spoken value has not started.
    """
    marker = '"spoken"'
    start = raw.find(marker)
    if start < 0:
        return ""
    rest = raw[start + len(marker) :].lstrip()
    if not rest.startswith(":"):
        return ""
    rest = rest[1:].lstrip()
    if not rest.startswith('"'):
        return ""
    return _decode_json_string(rest[1:])


def _decode_json_string(body: str) -> str:
    """Decode a JSON string body that may still be incomplete.

    Args:
        body: Characters after the opening quote.

    Returns:
        The decoded characters received so far. A trailing incomplete escape
        is held back.
    """
    out: list[str] = []
    index = 0
    while index < len(body):
        char = body[index]
        if char == '"':
            break
        if char != "\\":
            out.append(char)
            index += 1
            continue
        if index + 1 >= len(body):
            break
        nxt = body[index + 1]
        mapped = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\"}.get(nxt)
        if mapped is None:
            break
        out.append(mapped)
        index += 2
    return "".join(out)
