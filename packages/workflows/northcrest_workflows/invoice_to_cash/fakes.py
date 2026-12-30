"""Fake outside world for invoice_to_cash scenarios. Nothing real is charged, refunded, paid or sent."""

import copy

from northcrest_workflows.invoice_to_cash import rules
from northcrest_workflows.invoice_to_cash.workflow import WORKFLOW, InvoiceToCash

DEFAULT_CUSTOMER = {"id": "c1", "name": "Sam Ortiz", "phone": "5550100200", "jurisdiction": "home"}


class World:
    def __init__(self, config: dict, clock) -> None:
        self.cfg, self.clock = config, clock
        self.invoices_by_id: dict[str, dict] = {}
        self.payments: dict[str, dict] = {}
        self.held: list[dict] = []
        self.refunds: list[dict] = []
        self.credits: list[dict] = []
        self.fees: list[dict] = []
        self.vendor_payments: list[dict] = []
        self.chargeback_responses: list[dict] = []
        self.charges: list[dict] = []
        self.plans_set: list[dict] = []
        self.texts: list[dict] = []
        self.kpi: list[dict] = []
        self.stopped: set[str] = set()
        self.muted: set[str] = set(config.get("suppressed", []))
        self.disputes: set[str] = set()
        self.charge_results: dict[str, list[bool]] = {k: list(v) for k, v in config.get("charge_results", {}).items()}
        self._n = 0

    # Jobs, customers, estimates
    def job(self, job_id: str) -> dict:
        return dict(self.cfg.get("jobs", {}).get(job_id, {}))

    def customer(self, customer_id: str) -> dict:
        return {**DEFAULT_CUSTOMER, **self.cfg.get("customers", {}).get(customer_id, {"id": customer_id})}

    def tax_rate(self, jurisdiction: str) -> float:
        return self.cfg.get("tax_rate", 0.08)

    def estimate_for(self, job_id: str) -> dict | None:
        return copy.deepcopy(self.cfg.get("estimates", {}).get(job_id))

    def holidays(self) -> list[str]:
        return self.cfg.get("holidays", [])

    # Invoices
    def create_invoice(self, record: dict, key: str) -> str:
        for inv in self.invoices_by_id.values():
            if inv.get("key") == key:
                return inv["id"]
        self._n += 1
        inv_id = f"inv{self._n}"
        self.invoices_by_id[inv_id] = {**copy.deepcopy(record), "id": inv_id, "key": key}
        return inv_id

    def invoice(self, inv_id: str) -> dict:
        return copy.deepcopy(self.invoices_by_id[inv_id])

    def invoices(self) -> list[dict]:
        return [copy.deepcopy(i) for i in self.invoices_by_id.values()]

    def update_invoice(self, inv_id: str, fields: dict) -> None:
        self.invoices_by_id[inv_id].update(copy.deepcopy(fields))

    def link(self, inv_id: str) -> str:
        return f"https://pay.example.test/i/{inv_id}"

    def revise_invoice(self, inv_id: str, changes: dict, key: str) -> str:
        old = self.invoices_by_id[inv_id]
        if old["status"] == "draft":
            old.update(changes)
            return inv_id
        self._n += 1
        new_id = f"inv{self._n}"
        total = changes.get("total", old["total"])
        paid = old["paid"]
        self.invoices_by_id[new_id] = {**copy.deepcopy(old), **changes, "id": new_id, "key": key, "version": old["version"] + 1, "total": total}
        self.invoices_by_id[new_id].update(balance=rules.money(total - paid), supersedes=inv_id)
        old["status"], old["superseded_by"] = "superseded", new_id
        return new_id

    # Payments
    def has_payment(self, payment_id: str) -> bool:
        return payment_id in self.payments

    def record_payment(self, inv_id: str, payment_id: str, amount: float, new: dict, at: str) -> None:
        self.payments[payment_id] = {"invoice_id": inv_id, "amount": amount}
        inv = self.invoices_by_id[inv_id]
        inv.update(new)
        if new["status"] == "paid":
            inv["paid_at"] = at

    def hold_payment(self, inv_id: str, payment: dict, problem: str) -> None:
        self.held.append({"invoice_id": inv_id, "payment_id": payment["payment_id"], "amount": payment["amount"], "problem": problem})

    def refund(self, inv_id: str, amount: float, payment_id: str, key: str) -> None:
        self.refunds.append({"invoice_id": inv_id, "amount": amount, "payment_id": payment_id})

    def credit(self, inv_id: str, amount: float, key: str) -> None:
        inv = self.invoices_by_id[inv_id]
        inv["balance"] = rules.money(inv["balance"] - amount)
        self.credits.append({"invoice_id": inv_id, "amount": amount})

    def write_off(self, inv_id: str, key: str) -> float:
        inv = self.invoices_by_id[inv_id]
        amount = inv["balance"]
        inv.update(status="written_off", balance=0.0, written_off=amount)
        return amount

    def add_fee(self, inv_id: str, fee: float, key: str) -> None:
        inv = self.invoices_by_id[inv_id]
        inv["total"] = rules.money(inv["total"] + fee)
        inv["balance"] = rules.money(inv["balance"] + fee)
        self.fees.append({"invoice_id": inv_id, "fee": fee})

    def set_payment_plan(self, inv_id: str, installments: list, key: str) -> None:
        self.plans_set.append({"invoice_id": inv_id, "installments": installments})

    def charge_invoice(self, inv_id: str, amount: float, key: str, at: str) -> None:
        inv = self.invoices_by_id[inv_id]
        self.charges.append({"invoice_id": inv_id, "amount": amount})
        self.record_payment(inv_id, key, amount, rules.apply_payment(inv, amount), at)

    # Recurring plans
    def plan(self, plan_id: str) -> dict:
        return {
            "id": plan_id,
            "customer": self.customer(self.cfg.get("plans", {}).get(plan_id, {}).get("customer_id", "c1")),
            "update_link": f"https://pay.example.test/card/{plan_id}",
        }

    def charge_plan(self, plan_id: str, amount: float, key: str) -> bool:
        queue = self.charge_results.setdefault(plan_id, [])
        ok = queue.pop(0) if queue else True
        self.charges.append({"plan_id": plan_id, "amount": amount, "ok": ok})
        return ok

    # Vendors
    def vendor(self, vendor_id: str) -> dict:
        return {"id": vendor_id, "bank_account": "acct-on-file", **self.cfg.get("vendors", {}).get(vendor_id, {})}

    def pay_vendor(self, vendor_id: str, amount: float, key: str) -> None:
        self.vendor_payments.append({"vendor_id": vendor_id, "amount": amount})

    # Disputes and stops
    def suppressed(self, customer_id: str) -> bool:
        return customer_id in self.muted or customer_id in self.stopped

    def disputed(self, inv_id: str) -> bool:
        return inv_id in self.disputes

    def set_dispute(self, inv_id: str, customer_id: str, reason: str) -> None:
        self.disputes.add(inv_id)
        self.muted.add(customer_id)

    def submit_chargeback_response(self, inv_id: str, evidence: list, key: str) -> None:
        self.chargeback_responses.append({"invoice_id": inv_id, "evidence": evidence})

    def stop_customer(self, customer_id: str, notice: str) -> None:
        self.stopped.add(customer_id)

    # Consent, texts, events, clock
    def status(self, phone: str) -> str:
        return self.cfg.get("consent", {}).get(phone, self.cfg.get("default_consent", "ok"))

    def send(self, to: str, body: str, key: str) -> dict:
        self.texts.append({"to": to, "body": body})
        return {"id": f"sms{len(self.texts)}"}

    def emit(self, name: str, data: dict) -> None:
        self.kpi.append({"name": name, **data})

    def now(self):
        return self.clock()

    @staticmethod
    def _brief(inv: dict) -> dict:
        return {
            "status": inv["status"],
            "total": inv["total"],
            "paid": inv["paid"],
            "balance": inv["balance"],
            "version": inv["version"],
            "superseded_by": inv.get("superseded_by", ""),
        }

    def observe(self) -> dict:
        return {
            "texts": self.texts,
            "kpi": [e["name"] for e in self.kpi],
            "kpi_events": self.kpi,
            "invoices": {i: self._brief(v) for i, v in self.invoices_by_id.items()},
            "payments": sorted(self.payments),
            "held_payments": self.held,
            "refunds": self.refunds,
            "credits": self.credits,
            "late_fees": self.fees,
            "vendor_payments": self.vendor_payments,
            "chargeback_responses": self.chargeback_responses,
            "charges": self.charges,
            "payment_plans": self.plans_set,
            "disputes": sorted(self.disputes),
            "stopped": sorted(self.stopped),
        }


def build(config: dict, clock):
    world = World(config, clock)
    flow = InvoiceToCash(world, world, world, world, world)
    return WORKFLOW, flow.handlers(), flow.context, world
