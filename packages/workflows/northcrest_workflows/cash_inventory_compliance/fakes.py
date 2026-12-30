"""Fake outside world for cash_inventory_compliance scenarios. Nothing real is ordered, paid, submitted or sent."""

import copy
from datetime import timedelta

from northcrest_workflows.cash_inventory_compliance import rules
from northcrest_workflows.cash_inventory_compliance.workflow import WORKFLOW, CashInventoryCompliance

BASE_INPUTS = {
    "cash": 20000.0,
    "ar": [],
    "bills": [],
    "payroll": [],
    "plan_mrr": 0.0,
    "weekly_new_collections": 10000.0,
    "seasonality": dict.fromkeys(rules.MONTHS, 1.0),
    "overhead_weekly": 2000.0,
    "min_cash": 5000.0,
    "collect_current": 0.95,
    "collect_late": 0.6,
}


class World:
    def __init__(self, config: dict, clock) -> None:
        self.cfg, self.clock = config, clock
        self.inputs = {**copy.deepcopy(BASE_INPUTS), **config.get("cash", {})}
        self.vendors = {k: {"approved": True, "blocked": False, "bank_account": "acct-on-file", **v} for k, v in config.get("vendors", {}).items()}
        self.creds = [dict(c) for c in config.get("credentials", [])]
        self.assigned = {k: [dict(j) for j in v] for k, v in config.get("assigned", {}).items()}
        self.stock = {s["sku"]: dict(s) for s in config.get("stock", [])}
        self.saved: dict[str, list[dict]] = {}
        self.alerts: list[dict] = []
        self.texts: list[dict] = []  # always empty: this workflow has no way to text anyone
        self.kpi: list[dict] = []
        self.pos: dict[str, dict] = {}
        self.vendor_payments: list[dict] = []
        self.payroll_runs: list[str] = []
        self.bills: dict[str, dict] = {}
        self.price_updates: list[dict] = []
        self.substitutions: list[dict] = []
        self.adjustments: list[dict] = []
        self.stock_writeoffs: list[dict] = []
        self.exceptions_granted: set[str] = set()
        self.alerted_set: set[tuple[str, int]] = set()
        self.holds: list[dict] = []
        self.links: list[dict] = []
        self.permits: list[str] = []
        self.verifications: dict[str, dict] = {}
        self.unassigned: list[str] = []
        self.money_calls: list[str] = []
        self._n = 0

    # Cash
    def cash_inputs(self) -> dict:
        return copy.deepcopy(self.inputs)

    def save_forecast(self, on: str, weeks: list[dict]) -> None:
        self.saved[on] = copy.deepcopy(weeks)

    def forecast_records(self, today: str) -> list[dict]:
        out = []
        actual = self.cfg.get("actual_net", {})
        for weeks in self.saved.values():
            for w in weeks:
                if (rules.day(w["start"]) + timedelta(days=7)).isoformat() <= today:
                    out.append({"week_start": w["start"], "projected": w["net"], "actual": actual.get(w["start"])})
        return out

    def cost_rates(self) -> dict:
        return {"labor_cost_rate": 40.0, "truck_rate": 25.0, "overhead_rate": 15.0, **self.cfg.get("rates", {})}

    def completed_jobs(self) -> list[dict]:
        return [dict(j) for j in self.cfg.get("jobs", [])]

    # Inventory
    def stock_items(self) -> list[dict]:
        return [dict(s) for s in self.stock.values()]

    def vendor_ok(self, vendor_id: str) -> bool:
        v = self.vendors.get(vendor_id)
        return bool(v and v["approved"] and not v["blocked"])

    def draft_po(self, lines: list[dict], total: float, key: str) -> str:
        self._n += 1
        po_id = f"po{self._n}"
        self.pos[po_id] = {"status": "draft", "total": total, "lines": lines}
        return po_id

    def submit_po(self, po_id: str, key: str) -> None:
        self.pos[po_id]["status"] = "submitted"
        self.money_calls.append(f"po:{po_id}")

    def propose_price_update(self, sku: str, new_cost: float, change: float, key: str) -> dict:
        return {"sku": sku, "new_cost": new_cost, "change": change}

    def apply_price_update(self, proposal: dict, key: str) -> int:
        self.price_updates.append(proposal)
        return len(self.price_updates) + 1

    def alternates(self, sku: str) -> list[str]:
        return list(self.cfg.get("alternates", {}).get(sku, []))

    def substitute(self, sku: str, to: str, job_id: str, key: str) -> None:
        self.substitutions.append({"sku": sku, "to": to, "job_id": job_id})

    def adjust_stock(self, sku: str, location: str, counted: int, key: str) -> None:
        self.adjustments.append({"sku": sku, "location": location, "counted": counted})

    def write_off_stock(self, sku: str, qty: int, reason: str, key: str) -> None:
        self.stock_writeoffs.append({"sku": sku, "qty": qty})

    def open_returns(self) -> list[dict]:
        return [dict(r) for r in self.cfg.get("returns", [])]

    # Money out
    def bill_seen(self, key: str) -> bool:
        return key in self.bills

    def record_bill(self, key: str, bill: dict, idem: str) -> None:
        self.bills[key] = bill

    def pay_vendor(self, vendor_id: str, amount: float, key: str, idem: str) -> None:
        self.vendor_payments.append({"vendor_id": vendor_id, "amount": amount})
        self.money_calls.append(f"pay:{vendor_id}")

    def block_vendor(self, vendor_id: str, reason: str) -> None:
        self.vendors.setdefault(vendor_id, {"approved": False, "bank_account": ""}).update(blocked=True)

    def verification(self, vendor_id: str) -> dict | None:
        return self.verifications.get(vendor_id)

    def apply_vendor_change(self, vendor_id: str, bank: str, key: str) -> None:
        v = self.vendors.setdefault(vendor_id, {})
        v.update(approved=True, blocked=False)
        if bank:
            v["bank_account"] = bank

    def submit_payroll(self, period: str, key: str) -> None:
        self.payroll_runs.append(period)
        self.money_calls.append(f"payroll:{period}")

    # Compliance
    def credentials(self, tech: str | None = None) -> list[dict]:
        return [dict(c) for c in self.creds if tech is None or c["holder"] == tech]

    def alerted(self) -> set[tuple[str, int]]:
        return set(self.alerted_set)

    def mark_alerted(self, cred_id: str, threshold: int) -> None:
        self.alerted_set.add((cred_id, threshold))

    def exceptions(self) -> set[str]:
        return set(self.exceptions_granted)

    def grant_exception(self, cred_id: str, reason: str, key: str) -> None:
        self.exceptions_granted.add(cred_id)

    def assigned_jobs(self, tech: str) -> list[dict]:
        return [dict(j) for j in self.assigned.get(tech, [])]

    def unassign(self, job_id: str, key: str) -> None:
        self.unassigned.append(job_id)
        for jobs in self.assigned.values():
            jobs[:] = [j for j in jobs if j["id"] != job_id]

    def techs(self) -> list[str]:
        return sorted({c["holder"] for c in self.creds})

    def submit_permit(self, job_id: str, key: str) -> None:
        self.permits.append(job_id)

    def link_to_job(self, job_id: str, result: str) -> None:
        self.links.append({"job_id": job_id, "result": result})

    def hold_invoice(self, job_id: str, reason: str) -> None:
        self.holds.append({"job_id": job_id, "reason": reason})

    # Staff alerts, events, clock
    def notify_staff(self, subject: str, data: dict) -> None:
        self.alerts.append({"subject": subject, **data})

    def emit(self, name: str, data: dict) -> None:
        self.kpi.append({"name": name, **data})

    def now(self):
        return self.clock()

    # Scenario helpers: a person acting outside the engine
    def record_verification(self, vendor_id: str, by: str) -> None:
        self.verifications[vendor_id] = {"by": by}

    def observe(self) -> dict:
        return {
            "kpi": [e["name"] for e in self.kpi],
            "kpi_events": self.kpi,
            "staff_alerts": self.alerts,
            "pos": {k: {"status": v["status"], "total": v["total"]} for k, v in self.pos.items()},
            "vendor_payments": self.vendor_payments,
            "payroll_runs": self.payroll_runs,
            "money_calls": self.money_calls,
            "price_updates": self.price_updates,
            "substitutions": self.substitutions,
            "stock_adjustments": self.adjustments,
            "stock_writeoffs": self.stock_writeoffs,
            "exceptions": sorted(self.exceptions_granted),
            "invoice_holds": self.holds,
            "job_links": self.links,
            "permits": self.permits,
            "unassigned": self.unassigned,
            "vendor_blocked": sorted(k for k, v in self.vendors.items() if v.get("blocked")),
            "vendor_banks": {k: v.get("bank_account", "") for k, v in self.vendors.items()},
            "forecasts_saved": sorted(self.saved),
            "texts": self.texts,
        }


def build(config: dict, clock):
    world = World(config, clock)
    flow = CashInventoryCompliance(world, world, world)
    return WORKFLOW, flow.handlers(), flow.context, world
