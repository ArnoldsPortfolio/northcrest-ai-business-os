"""The model may offer at most two slots, and only ones the tool returned."""

from __future__ import annotations


class OfferGuard:
    def check(self, reply: str, tool_result: dict | None) -> str:
        slots = list((tool_result or {}).get("slots") or [])
        allowed = {str(slot.get("spoken") or "") for slot in slots[:2]}
        allowed_ids = {str(slot.get("slot_id") or "") for slot in slots[:2]}
        if not reply:
            return reply
        mentioned = [slot for slot in slots if str(slot.get("spoken") or "") and str(slot.get("spoken")) in reply]
        if len(mentioned) > 2:
            return _safe(slots)
        for slot in slots[2:]:
            spoken = str(slot.get("spoken") or "")
            if spoken and spoken in reply:
                return _safe(slots)
            slot_id = str(slot.get("slot_id") or "")
            if slot_id and slot_id in reply and slot_id not in allowed_ids:
                return _safe(slots)
        if "slot-" in reply and not any(slot_id and slot_id in reply for slot_id in allowed_ids):
            if not any(spoken and spoken in reply for spoken in allowed):
                return _safe(slots)
        return reply


def _safe(slots: list[dict]) -> str:
    offered = [str(slot.get("spoken") or "") for slot in slots[:2] if slot.get("spoken")]
    if not offered:
        return "I do not have an opening to offer yet. What day works for you?"
    if len(offered) == 1:
        return f"I have {offered[0]}. Does that work?"
    return f"I have {offered[0]} or {offered[1]}. Which works better?"
