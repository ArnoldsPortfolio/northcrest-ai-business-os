"""Load prior messages and a fleet snapshot. Memories are a later phase."""

from northcrest_assistant.context import ContextBuilder
from northcrest_assistant.ports import FleetReadPort, ThreadStorePort

_HISTORY = 12
_RECORDS = 20


class LoadContext:
    def __init__(self, threads: ThreadStorePort, fleet: FleetReadPort, builder: ContextBuilder) -> None:
        self._threads = threads
        self._fleet = fleet
        self._builder = builder

    def run(self, state: dict) -> dict:
        history = self._threads.list_messages(state["thread_id"], _HISTORY)
        fleet = self._snapshot()
        return {
            "history": history,
            "fleet": fleet,
            "instructions": self._builder.instructions(fleet),
        }

    def _snapshot(self) -> dict:
        return {
            "counts": self._fleet.counts(),
            "quotes": self._fleet.list_records("quotes", _RECORDS),
            "invoices": self._fleet.list_records("invoices", _RECORDS),
            "escalations": self._fleet.list_records("escalations", _RECORDS),
            "leads": self._fleet.list_records("leads", _RECORDS),
            "appointments": self._fleet.list_records("appointments", _RECORDS),
            "metrics": self._fleet.metrics(),
            "activity": self._fleet.activity(8),
        }
