"""Record spend and the ratios beside it."""

from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from northcrest_spend.access import SpendAccess
from northcrest_spend.errors import SpendForbidden, SpendRejected
from northcrest_spend.ratios import SpendRatios


class SpendDesk:
    def __init__(self, store) -> None:
        self._store = store
        self._access = SpendAccess()
        self._ratios = SpendRatios()

    def list(self, role: str, start: date | None, end: date | None) -> dict:
        self._allow(role)
        rows = self._store.between(start, end)
        return {"entries": rows, "ratios": self._ratios.summarize(rows, self._store.leads())}

    def add(self, role: str, actor: str, channel: str, campaign: str, spent_on: str, amount: str, note: str, external_id: str) -> dict:
        self._allow(role)
        if not channel.strip():
            raise SpendRejected("Name the place the money was spent, such as web or phone.")
        parsed_amount = _amount(amount)
        if parsed_amount is None or parsed_amount < 0:
            raise SpendRejected("Enter a spend amount of zero or more.")
        try:
            day = date.fromisoformat(spent_on)
        except ValueError as exc:
            raise SpendRejected("Use a date like 2026-12-01.") from exc
        saved = self._store.add(channel, campaign, day, parsed_amount, note, external_id, actor)
        return {"id": str(saved["id"]), "amount": str(saved["amount"])}

    def _allow(self, role: str) -> None:
        refusal = self._access.refusal(role)
        if refusal:
            raise SpendForbidden(refusal)


def _amount(value: str) -> Decimal | None:
    try:
        return Decimal(value.replace("$", "").replace(",", "").strip())
    except (InvalidOperation, AttributeError):
        return None


def speed_hours(created: datetime | None, contacted: datetime | None) -> float | None:
    if created is None or contacted is None:
        return None
    return round((contacted - created).total_seconds() / 3600, 2)
