"""Load prior messages and a fleet snapshot. Memories are a later phase."""

from datetime import datetime, timedelta, timezone

from northcrest_governance.service import GovernanceService

from northcrest_assistant.agent_catalog import PERSONAL_KEY, PLACEHOLDER_TOOLS, AgentCatalog
from northcrest_assistant.context import ContextBuilder
from northcrest_assistant.personality import prompt_note
from northcrest_assistant.ports import FleetReadPort, ThreadStorePort

_HISTORY = 12
_RECORDS = 20
_KIND_FOR = {
    "list_leads": "leads",
    "list_quotes": "quotes",
    "list_invoices": "invoices",
    "list_appointments": "appointments",
    "list_escalations": "escalations",
    "list_jobs": "jobs",
    "list_reviews": "reviews",
    "list_payments": "payments",
}


class LoadContext:
    def __init__(
        self,
        threads: ThreadStorePort,
        fleet: FleetReadPort,
        builder: ContextBuilder,
        governance: GovernanceService | None = None,
        catalog: AgentCatalog | None = None,
        personalities=None,
    ) -> None:
        self._threads = threads
        self._fleet = fleet
        self._builder = builder
        self._governance = governance
        self._catalog = catalog or AgentCatalog()
        self._personalities = personalities

    def run(self, state: dict) -> dict:
        spec = self._catalog.get(state.get("agent_key"))
        history = self._threads.list_messages(state["thread_id"], _HISTORY)
        fleet = self._snapshot(spec.key, spec.tool_names, spec.name)
        note = self._note(spec.key)
        instructions = self._builder.for_agent(spec.persona, fleet, spec.key == PERSONAL_KEY, personality=note)
        if self._governance is None:
            return {
                "history": history,
                "fleet": fleet,
                "instructions": instructions,
                "tool_names": spec.tool_names,
                "agent_key": spec.key,
            }
        prepared = self._governance.prepare_turn(_governance_agent(spec.key), state.get("user_text") or "", "chat")
        governed = self._builder.for_agent(spec.persona, fleet, spec.key == PERSONAL_KEY, prepared.prompt, note)
        update = {
            "history": history,
            "fleet": fleet,
            "instructions": governed,
            "tool_names": spec.tool_names,
            "agent_key": spec.key,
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

    def records_for(self, agent_key: str, tool_names: tuple[str, ...], name: str) -> dict:
        return self._snapshot(agent_key, tool_names, name)

    def _snapshot(self, agent_key: str, tool_names: tuple[str, ...], name: str) -> dict:
        if agent_key == PERSONAL_KEY:
            return self._personal()
        fleet: dict = {"agent_name": name, "placeholders": [tool for tool in tool_names if tool in PLACEHOLDER_TOOLS]}
        for tool in tool_names:
            kind = _KIND_FOR.get(tool)
            if kind is None:
                continue
            fleet[kind] = self._fleet.list_records(kind, _RECORDS)
        return fleet

    def _note(self, agent_key: str) -> str:
        if self._personalities is None:
            return ""
        return prompt_note(self._personalities.effective(agent_key))

    def _sales_this_month(self) -> dict:
        now = datetime.now(timezone.utc)
        start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        summary = self._fleet.sales_summary(start, now + timedelta(days=1))
        return {
            "month": f"{now:%Y-%m}",
            **summary,
            "note": "Only this month is loaded. If asked about another period, say you only have this month here.",
        }

    def _personal(self) -> dict:
        return {
            "sales_this_month": self._sales_this_month(),
            "counts": self._fleet.counts(),
            "quotes": self._fleet.list_records("quotes", _RECORDS),
            "invoices": self._fleet.list_records("invoices", _RECORDS),
            "escalations": self._fleet.list_records("escalations", _RECORDS),
            "leads": self._fleet.list_records("leads", _RECORDS),
            "appointments": self._fleet.list_records("appointments", _RECORDS),
            "metrics": self._fleet.metrics(),
            "activity": self._fleet.activity(8),
        }


def _governance_agent(agent_key: str) -> str:
    if agent_key == PERSONAL_KEY:
        return "personal_assistant"
    return agent_key.replace("-", "_")
