"""Public suggestion shape. Dollar amounts stay strings."""

from decimal import Decimal

from northcrest_assistant.schemas import Suggestion


class SuggestionPresenter:
    def one(self, row: Suggestion) -> dict:
        return {
            "id": row.id,
            "title": row.title,
            "reason": row.reason,
            "action_kind": row.action_kind,
            "gate_kind": row.gate_kind,
            "money_impact_amount": self._money(row.money_impact_amount),
            "status": row.status,
            "score": str(row.score),
            "dedupe_key": row.dedupe_key,
            "prompt": "" if row.action_kind == "show_clear" else row.title,
        }

    def many(self, rows: list[Suggestion]) -> list[dict]:
        return [self.one(row) for row in rows]

    def _money(self, amount: Decimal | None) -> str | None:
        if amount is None:
            return None
        return str(amount.quantize(Decimal("0.01")))
