"""Which send kind needs which consent channel. Flags on the caller are not read here."""

from northcrest_core.consent import CHANNELS, OVERRIDE_KEYS

_FIXED = {
    "send_sms": "sms",
    "send_nudge": "sms",
    "send_email": "email",
    "outbound_call": "voice",
}
_CHOICE = frozenset({"queue_message", "send_payment_link"})


def has_override(arguments: dict, facts: dict) -> bool:
    return bool((set(arguments) | set(facts)) & OVERRIDE_KEYS)


def channel_for(kind: str, arguments: dict) -> str:
    fixed = _FIXED.get(kind)
    if fixed:
        return fixed
    if kind not in _CHOICE:
        return ""
    raw = str(arguments.get("channel") or arguments.get("handoff_reason") or "")
    if raw in CHANNELS:
        return raw
    return ""


def address_for(channel: str, arguments: dict) -> str:
    if channel == "email":
        return str(arguments.get("email") or arguments.get("to") or "")
    return str(arguments.get("phone") or arguments.get("to") or "")
