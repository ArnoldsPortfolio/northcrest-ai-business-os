"""Match a caller time choice to a slot offered on this call."""

from __future__ import annotations

OPERATOR_MESSAGES: dict[str, str] = {
    "slot_matched": "The caller chose a time that was offered on this call.",
    "slot_unmatched": "The caller did not choose one of the times offered on this call.",
    "no_offer": "No times have been offered on this call yet.",
}


def offered_slot_id(heard: str, availability: dict | None) -> str:
    """Return the offered slot id the caller named, or an empty string.

    Args:
        heard: The latest caller utterance.
        availability: The last get_availability result on this call.

    Returns:
        The matching slot_id when exactly one offered time is named. Empty when
        nothing was offered, nothing matched, or more than one offered time matched.
    """
    slots = list((availability or {}).get("slots") or [])[:2]
    if not slots:
        return ""
    text = str(heard or "").strip().lower()
    if not text:
        return ""
    matched = [slot for slot in slots if _names_slot(text, slot)]
    if len(matched) != 1:
        return ""
    return str(matched[0].get("slot_id") or "")


def _names_slot(heard: str, slot: dict) -> bool:
    """Return whether the utterance names this offered slot.

    Args:
        heard: Lowercased caller utterance.
        slot: One offered slot with slot_id and spoken time.

    Returns:
        True when the slot id or the spoken time appears in the utterance.
    """
    slot_id = str(slot.get("slot_id") or "").strip().lower()
    spoken = str(slot.get("spoken") or "").strip().lower()
    if slot_id and slot_id in heard:
        return True
    return bool(spoken) and spoken in heard
