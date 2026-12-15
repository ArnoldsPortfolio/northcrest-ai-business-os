"""Search a technician's day and hold one offered slot. The second hold loses."""

import threading


class SlotBook:
    """In-memory stand-in for appointments_no_overlap. One slot, one winner."""

    def __init__(self) -> None:
        self._held: set[str] = set()
        self._lock = threading.Lock()

    def offer(self, _limit: int = 3) -> list[dict]:
        return [{"id": "slot-1", "skill": "hvac", "gap_minutes": 40, "technician_id": "tech-1"}]

    def hold(self, command: dict) -> dict:
        slot_id = str(command.get("id") or "")
        with self._lock:
            if slot_id in self._held:
                return {"ok": False, "conflict": True}
            self._held.add(slot_id)
            return {"ok": True, "appointment_id": f"apt-{slot_id}"}


class ScheduleSearch:
    def __init__(self, book: SlotBook) -> None:
        self._book = book

    def read(self, _arguments: dict) -> list[dict]:
        return self._book.offer(3)


class BookSlot:
    def __init__(self, book: SlotBook) -> None:
        self._book = book

    def read(self, arguments: dict) -> dict:
        offered = {str(slot["id"]) for slot in self._book.offer(3)}
        slot_id = str(arguments.get("slot_id") or "")
        if slot_id not in offered:
            return {"ok": False, "reason": "slot was not offered"}
        return self._book.hold({"id": slot_id})
