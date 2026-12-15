"""Two voice bookings of one slot produce one winner. The database constraint stays in the migration."""

import threading
from pathlib import Path

from northcrest_harness.session import StaffSession
from northcrest_workflows.flows.schedule_book import BookSlot, ScheduleSearch, SlotBook
from northcrest_workflows.flows.voice import run_voice

_SESSION = StaffSession("tenant-summit", "owner", "user-1")


class _Model:
    def next_action(self, message: str, observations: tuple[str, ...]) -> dict:
        _ = message
        if not observations:
            return {"type": "tool", "name": "schedule_search", "arguments": {}}
        if len(observations) == 1:
            return {"type": "tool", "name": "book_slot", "arguments": {"slot_id": "slot-1"}}
        return {"type": "final", "text": "Booked the offered slot."}


def test_voice_searches_and_books_an_offered_slot() -> None:
    book = SlotBook()
    result = run_voice(
        {"text": "Tuesday morning"},
        _SESSION,
        _Model(),
        {"schedule_search": ScheduleSearch(book), "book_slot": BookSlot(book)},
    )
    assert result.status == "succeeded"
    assert "slot-1" in book._held


def test_two_calls_cannot_both_hold_the_same_slot() -> None:
    book = SlotBook()
    results: list[dict] = []

    def _once() -> None:
        results.append(book.hold({"id": "slot-1"}))

    first = threading.Thread(target=_once)
    second = threading.Thread(target=_once)
    first.start()
    second.start()
    first.join()
    second.join()
    winners = [item for item in results if item.get("ok")]
    conflicts = [item for item in results if item.get("conflict")]
    assert len(winners) == 1
    assert len(conflicts) == 1


def test_overlap_constraint_remains_in_the_migration() -> None:
    sql = Path("alembic/versions/0001_initial.sql").read_text()
    assert "appointments_no_overlap" in sql
