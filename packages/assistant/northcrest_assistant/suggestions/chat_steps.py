"""Next steps for one chat turn. Steps about what the owner is discussing come first; the rest rank by money and priority."""

from northcrest_assistant.schemas import NewSuggestion
from northcrest_assistant.suggestions.rules import OpenEscalationRule, OpenLeadRule, QuotesWaitingRule, UnpaidInvoiceRule
from northcrest_assistant.suggestions.topics import topic_hits

_LIMIT = 3


class ChatNextSteps:
    def __init__(self, limit: int = _LIMIT) -> None:
        self._limit = limit
        self._rules = (QuotesWaitingRule(), UnpaidInvoiceRule(), OpenEscalationRule(), OpenLeadRule())

    def propose(self, fleet: dict, thread_id: str, context: str = "") -> list[NewSuggestion]:
        found: list[NewSuggestion] = []
        for rule in self._rules:
            found.extend(rule.candidates(fleet, thread_id))
        if not found:
            return []
        hits = topic_hits(context)
        ranked = sorted(found, key=lambda item: (hits.get(item.rule_key, 0), item.score, -item.priority), reverse=True)
        return ranked[: self._limit]

    def fallback(self) -> dict:
        return {
            "id": "nothing-open",
            "thread_id": None,
            "rule_key": "nothing_open",
            "title": "Nothing needs you right now",
            "reason": "No quotes are waiting, no invoices have a balance, and no escalations are open. "
            "You could review agent error rates on the Agents page when you have a minute.",
            "action_kind": "show_clear",
            "gate_kind": "none",
            "required_role": "owner",
            "priority": 5,
            "money_impact_amount": None,
            "score": "0.000",
            "status": "proposed",
            "dedupe_key": "nothing_open",
            "prompt": "",
        }
