"""Load prior messages and a fleet snapshot. Memories are a later phase."""

from northcrest_governance.service import GovernanceService

from northcrest_assistant.context import ContextBuilder
from northcrest_assistant.ports import FleetReadPort, ThreadStorePort

_HISTORY = 12
_RECORDS = 20


class LoadContext:
    def __init__(
        self,
        threads: ThreadStorePort,
        fleet: FleetReadPort,
        builder: ContextBuilder,
        governance: GovernanceService | None = None,
    ) -> None:
        self._threads = threads
        self._fleet = fleet
        self._builder = builder
        self._governance = governance

    def run(self, state: dict) -> dict:
        history = self._threads.list_messages(state["thread_id"], _HISTORY)
        fleet = self._snapshot()
        if self._governance is None:
            return {"history": history, "fleet": fleet, "instructions": self._builder.instructions(fleet)}
        prepared = self._governance.prepare_turn("personal_assistant", state.get("user_text") or "", "chat")
        update = {
            "history": history,
            "fleet": fleet,
            "instructions": self._builder.instructions(fleet, prepared.prompt),
            "policy_version": prepared.policy_version,
            "governance_run_id": prepared.run_id,
            "user_text": prepared.stored_text or state.get("user_text") or "",
            "model_text": prepared.model_text,
            "verifier_trace": [line for line in prepared.trace if line],
        }
        if prepared.stop:
            update["stop_reason"] = prepared.stop
            update["reply_text"] = prepared.reply
            update["pending"] = []
        return update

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
