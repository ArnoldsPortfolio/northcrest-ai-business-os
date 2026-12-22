"""The only tools a live caller can reach. No owner, money, or inbox tools."""

from __future__ import annotations

TOOL_NAMES = ("check_slots", "book_appointment", "capture_lead", "transfer_call")


def tool_specs() -> list[dict]:
    return [
        _fn(
            "check_slots",
            "Look up real open appointment times for this company. Offer only the slot_id values this returns.",
            {"day_hint": _str("What the caller said about timing, such as Tuesday morning. Empty if they did not say.")},
            [],
        ),
        _fn(
            "book_appointment",
            "Book one slot_id that check_slots just returned, and save the caller as a lead. Read the time back before calling this.",
            {
                "slot_id": _str("The slot_id from check_slots."),
                "name": _str("The caller's name."),
                "problem": _str("What they need done, in their words."),
            },
            ["slot_id", "name", "problem"],
        ),
        _fn(
            "capture_lead",
            "Save the caller's name, phone, and issue when they are not booking a time. The calling number is already known.",
            {
                "name": _str("The caller's name."),
                "problem": _str("What they need, in their words."),
                "phone": _str("A different callback number, only if they gave one."),
            },
            ["name", "problem"],
        ),
        _fn(
            "transfer_call",
            "Connect this call to the company's saved person. Use it for a live representative, or immediately for an emergency. Do not invent a phone number.",
            {
                "emergency": {"type": "boolean", "description": "True for gas, smoke, fire, flood, or any other emergency."},
                "summary": _str("One short sentence about why they need a person."),
            },
            ["emergency", "summary"],
        ),
    ]


def _fn(name: str, description: str, properties: dict, required: list[str]) -> dict:
    schema: dict = {"type": "object", "properties": properties, "additionalProperties": False}
    if required:
        schema["required"] = required
    return {"type": "function", "name": name, "description": description, "parameters": schema}


def _str(description: str) -> dict:
    return {"type": "string", "description": description}
