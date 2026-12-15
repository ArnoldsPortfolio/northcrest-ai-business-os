"""Role gates for money fields. Technicians do not see invoice totals."""

_MONEY_KEYS = (
    "total_cents",
    "balance_cents",
    "margin_bps",
    "unit_price_cents",
    "unit_cost_cents",
    "total_amount",
    "balance_amount",
    "unit_price",
    "unit_cost",
    "budget_amount",
    "cost_amount",
)


_HIDE_MONEY = frozenset({"technician", "admin"})


def redact_money(row: dict, role: str) -> dict:
    if role not in _HIDE_MONEY:
        return dict(row)
    hidden = {key: None for key in _MONEY_KEYS if key in row}
    return {**row, **hidden, "money_hidden": True}
