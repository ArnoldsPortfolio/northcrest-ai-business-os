"""The versioned price book and the estimate math. Pure functions, no I/O.

A price book is plain data: labor price and cost rates, parts markup, trip fee, tax rate, the margin floor, thresholds, and flat-rate tasks with
good, better and best variants. Editing never changes a version in place: `edit` returns a new version and the old one stays on file, so an
estimate always names the version it used.
"""

import copy

TIERS = ("good", "better", "best")
EDIT_ROLES = ("owner",)
DEFAULT_BOOK = {
    "version": 1,
    "labor_rate": 120.0,
    "labor_cost_rate": 60.0,
    "markup": 0.5,
    "trip_fee": 89.0,
    "trip_cost": 30.0,
    "tax_rate": 0.08,
    "margin_floor": 0.30,
    "send_gate_amount": 2500.0,
    "default_validity_days": 30,
    "max_validity_days": 60,
    "deposit_pct": 0.25,
    "deposit_min_total": 1000.0,
    "tasks": {
        "capacitor_swap": {
            "keywords": ["capacitor", "won't start", "hums"],
            "hours": {"good": 1.0, "better": 1.0, "best": 1.5},
            "parts": {
                "good": [{"sku": "cap-basic", "cost": 25.0, "qty": 1}],
                "better": [{"sku": "cap-dual", "cost": 45.0, "qty": 1}],
                "best": [{"sku": "cap-dual", "cost": 45.0, "qty": 1}, {"sku": "contactor", "cost": 30.0, "qty": 1}],
            },
        },
        "drain_clear": {
            "keywords": ["clog", "drain", "backed up"],
            "hours": {"good": 1.0, "better": 1.5, "best": 2.0},
            "parts": {
                "good": [],
                "better": [{"sku": "cleanout-cap", "cost": 12.0, "qty": 1}],
                "best": [{"sku": "cleanout-cap", "cost": 12.0, "qty": 1}, {"sku": "camera-scan", "cost": 40.0, "qty": 1}],
            },
        },
        "furnace_replace": {
            "keywords": ["replace furnace", "furnace is dead", "new furnace"],
            "hours": {"good": 6.0, "better": 7.0, "best": 8.0},
            "parts": {
                "good": [{"sku": "furnace-80", "cost": 2000.0, "qty": 1}],
                "better": [{"sku": "furnace-92", "cost": 2600.0, "qty": 1}],
                "best": [{"sku": "furnace-97", "cost": 3400.0, "qty": 1}],
            },
        },
    },
}


def money(value: float) -> float:
    return round(float(value) + 1e-9, 2)


def option(book: dict, code: str, tier: str, discount_pct: float = 0.0, taxable: bool = True) -> dict:
    """One priced tier. Parts are cost plus markup; tax is on parts only; margin is on the price after discount and before tax."""
    task = book["tasks"][code]
    hours, parts = task["hours"][tier], task["parts"][tier]
    labor = money(hours * book["labor_rate"])
    parts_cost = sum(p["cost"] * p["qty"] for p in parts)
    parts_price = money(parts_cost * (1 + book["markup"]))
    subtotal = money(labor + parts_price + book["trip_fee"])
    discount = money(subtotal * discount_pct)
    net = money(subtotal - discount)
    cost = money(hours * book["labor_cost_rate"] + parts_cost + book["trip_cost"])
    tax = money(parts_price * book["tax_rate"]) if taxable else 0.0
    lines = [{"kind": "labor", "desc": f"{task['hours'][tier]} h labor", "amount": labor}, {"kind": "trip", "desc": "Trip fee", "amount": book["trip_fee"]}]
    lines += [{"kind": "part", "sku": p["sku"], "qty": p["qty"], "amount": money(p["cost"] * p["qty"] * (1 + book["markup"]))} for p in parts]
    return {
        "tier": tier,
        "task": code,
        "lines": lines,
        "subtotal": subtotal,
        "discount": discount,
        "tax": tax,
        "total": money(net + tax),
        "cost": cost,
        "margin": round((net - cost) / net, 4) if net else 0.0,
        "book_version": book["version"],
    }


def options(book: dict, code: str, discount_pct: float = 0.0, taxable: bool = True) -> list[dict]:
    return [option(book, code, tier, discount_pct, taxable) for tier in TIERS]


def below_floor(book: dict, opts: list[dict]) -> list[str]:
    return [o["tier"] for o in opts if o["margin"] < book["margin_floor"]]


def custom_line(desc: str, amount: float, cost: float) -> dict:
    return {"kind": "custom", "desc": desc, "amount": money(amount), "cost": money(cost)}


def with_custom(opt: dict, customs: list[dict]) -> dict:
    """Adds custom (not in the price book) lines to a tier and recomputes margin and total."""
    extra, extra_cost = sum(c["amount"] for c in customs), sum(c["cost"] for c in customs)
    net = money(opt["subtotal"] + extra - opt["discount"])
    cost = money(opt["cost"] + extra_cost)
    return {
        **opt,
        "lines": [*opt["lines"], *customs],
        "subtotal": money(opt["subtotal"] + extra),
        "total": money(net + opt["tax"]),
        "cost": cost,
        "margin": round((net - cost) / net, 4) if net else 0.0,
    }


def edit(book: dict, changes: dict, role: str) -> dict:
    """A new version of the book with `changes` applied (top-level keys only). Owner only; the old version is untouched."""
    if role not in EDIT_ROLES:
        raise PermissionError("Only the owner can edit the price book")
    new = copy.deepcopy(book)
    new.update({k: v for k, v in changes.items() if k not in ("version", "tasks")})
    if "tasks" in changes:
        new["tasks"] = {**book["tasks"], **changes["tasks"]}
    new["version"] = book["version"] + 1
    return new


def match_task(book: dict, text: str) -> str:
    """The flat-rate task whose keywords appear in the job notes, or an empty string. First match in book order."""
    low = (text or "").lower()
    return next((code for code, task in book["tasks"].items() if any(k in low for k in task["keywords"])), "")
