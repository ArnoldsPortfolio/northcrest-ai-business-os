"""The invoice desk: one entry point for the route. Reads, changes, settings, and the automation run."""

from datetime import date, datetime, timezone

from northcrest_invoicing import settings as cfg
from northcrest_invoicing.automation import InvoiceAutomation
from northcrest_invoicing.bank_actions import BankActions
from northcrest_invoicing.board import InvoiceBoard, guard
from northcrest_invoicing.errors import InvoicingNotFound, InvoicingRejected
from northcrest_invoicing.finance_actions import FinanceActions
from northcrest_invoicing.finance_board import FinanceBoard
from northcrest_invoicing.payable_actions import PayableActions
from northcrest_invoicing.receivable_actions import ReceivableActions, _amount, _day, _text

CADENCES = ("weekly", "monthly", "quarterly")


class InvoiceDesk:
    def __init__(self, store, now: datetime | None = None) -> None:
        self._store = store
        self._now = now or datetime.now(timezone.utc)
        self._today: date = self._now.date()
        self._settings = cfg.merged(store.settings())
        self.board = InvoiceBoard(store, self._today)
        self._customers = ReceivableActions(store, self._now)
        self._suppliers = PayableActions(store, self._now, self._settings)
        self.finance = FinanceBoard(store, self._today)
        self._finance = FinanceActions(store, self._now)
        self._bank = BankActions(store)

    # customer invoices ---------------------------------------------------

    def _receivable_result(self, role: str, invoice_id: str, message: str) -> dict:
        return {"message": message, "invoice": self.board.receivable(role, invoice_id)}

    def create_invoice(self, role: str, user_id: str, raw: dict) -> dict:
        guard(role)
        invoice_id = self._customers.create(user_id, raw)
        if raw.get("send_now"):
            message = self._customers.send(user_id, invoice_id, bool(raw.get("online_payment")))
            return self._receivable_result(role, invoice_id, message)
        return self._receivable_result(role, invoice_id, "Draft invoice created")

    def update_invoice(self, role: str, user_id: str, invoice_id: str, raw: dict) -> dict:
        guard(role)
        self._customers.update(user_id, invoice_id, raw)
        return self._receivable_result(role, invoice_id, "Invoice updated")

    def send_invoice(self, role: str, user_id: str, invoice_id: str, raw: dict) -> dict:
        guard(role)
        return self._receivable_result(role, invoice_id, self._customers.send(user_id, invoice_id, bool(raw.get("online_payment"))))

    def remind(self, role: str, user_id: str, invoice_id: str) -> dict:
        guard(role)
        return self._receivable_result(role, invoice_id, self._customers.remind(user_id, invoice_id))

    def record_payment(self, role: str, user_id: str, invoice_id: str, raw: dict) -> dict:
        guard(role)
        return self._receivable_result(role, invoice_id, self._customers.record_payment(user_id, invoice_id, raw))

    def dispute(self, role: str, user_id: str, invoice_id: str, reason: object) -> dict:
        guard(role)
        return self._receivable_result(role, invoice_id, self._customers.dispute(user_id, invoice_id, reason))

    def resolve_dispute(self, role: str, user_id: str, invoice_id: str, raw: dict) -> dict:
        guard(role)
        return self._receivable_result(role, invoice_id, self._customers.resolve_dispute(user_id, invoice_id, raw))

    def set_reminders(self, role: str, user_id: str, invoice_id: str, on: bool) -> dict:
        guard(role)
        return self._receivable_result(role, invoice_id, self._customers.set_reminders(user_id, invoice_id, on))

    def reconcile(self, role: str, user_id: str, payment_id: str, invoice_id: str) -> dict:
        guard(role)
        message = self._customers.reconcile(user_id, payment_id, invoice_id)
        return self._receivable_result(role, invoice_id, message)

    # supplier invoices ----------------------------------------------------

    def _payable_result(self, role: str, payable_id: str, message: str) -> dict:
        return {"message": message, "invoice": self.board.payable(role, payable_id)}

    def capture(self, role: str, user_id: str, raw: dict) -> dict:
        guard(role)
        payable_id = self._suppliers.capture(user_id, raw)
        return self._payable_result(role, payable_id, "Supplier invoice added")

    def update_payable(self, role: str, user_id: str, payable_id: str, raw: dict) -> dict:
        guard(role)
        self._suppliers.update(user_id, payable_id, raw)
        return self._payable_result(role, payable_id, "Supplier invoice updated")

    def submit(self, role: str, user_id: str, payable_id: str) -> dict:
        guard(role)
        return self._payable_result(role, payable_id, self._suppliers.route(payable_id, user_id))

    def approve(self, role: str, user_id: str, payable_id: str) -> dict:
        guard(role)
        return self._payable_result(role, payable_id, self._suppliers.approve(role, user_id, payable_id))

    def schedule(self, role: str, user_id: str, payable_id: str, raw: dict) -> dict:
        guard(role)
        return self._payable_result(role, payable_id, self._suppliers.schedule(user_id, payable_id, raw))

    def mark_paid(self, role: str, user_id: str, payable_id: str, raw: dict) -> dict:
        guard(role)
        return self._payable_result(role, payable_id, self._suppliers.mark_paid(role, user_id, payable_id, raw))

    def block(self, role: str, user_id: str, payable_id: str, reason: object) -> dict:
        guard(role)
        return self._payable_result(role, payable_id, self._suppliers.block(user_id, payable_id, reason))

    def unblock(self, role: str, user_id: str, payable_id: str, note: object) -> dict:
        guard(role)
        return self._payable_result(role, payable_id, self._suppliers.unblock(user_id, payable_id, note))

    def match(self, role: str, user_id: str, payable_id: str, spend_id: str | None) -> dict:
        guard(role)
        return self._payable_result(role, payable_id, self._suppliers.match(user_id, payable_id, spend_id))

    def resolve_flag(self, role: str, user_id: str, payable_id: str, flag: str, note: object) -> dict:
        guard(role)
        return self._payable_result(role, payable_id, self._suppliers.resolve_flag(user_id, payable_id, flag, note))

    # expenses, budgets, compliance ---------------------------------------

    def create_expense(self, role: str, user_id: str, raw: dict) -> dict:
        guard(role)
        expense_id = self._finance.create_expense(user_id, raw)
        return {"message": "Expense submitted for approval", "expense": self.finance.expense(role, expense_id)}

    def update_expense(self, role: str, user_id: str, expense_id: str, raw: dict) -> dict:
        guard(role)
        self._finance.update_expense(user_id, expense_id, raw)
        return {"message": "Expense updated", "expense": self.finance.expense(role, expense_id)}

    def decide_expense(self, role: str, user_id: str, expense_id: str, approve: bool, note: object = "") -> dict:
        guard(role)
        message = self._finance.decide(role, user_id, expense_id, approve, note)
        return {"message": message, "expense": self.finance.expense(role, expense_id)}

    def save_budgets(self, role: str, user_id: str, raw: object) -> dict:
        guard(role)
        message = self._finance.save_budgets(role, user_id, raw)
        return {"message": message, **self.finance.budgets(role)}

    def add_compliance(self, role: str, user_id: str, raw: dict) -> dict:
        guard(role)
        self._finance.add_compliance(user_id, raw)
        return {"message": "Date added", **self.finance.compliance(role)}

    def complete_compliance(self, role: str, user_id: str, item_id: str, done: bool) -> dict:
        guard(role)
        message = self._finance.complete_compliance(user_id, item_id, done)
        return {"message": message, **self.finance.compliance(role)}

    # bank lines -------------------------------------------------------------

    def import_bank(self, role: str, user_id: str, text: object) -> dict:
        guard(role)
        result = self._bank.import_statement(user_id, text)
        return {"message": f"{result['added']} lines added, {result['matched']} matched", "result": result, **self.finance.bank(role)}

    def match_bank(self, role: str, user_id: str, line_id: str, kind: object, record_id: object) -> dict:
        guard(role)
        return {"message": self._bank.match(user_id, line_id, kind, record_id), **self.finance.bank(role)}

    def unmatch_bank(self, role: str, user_id: str, line_id: str) -> dict:
        guard(role)
        return {"message": self._bank.unmatch(user_id, line_id), **self.finance.bank(role)}

    def ignore_bank(self, role: str, user_id: str, line_id: str, note: object) -> dict:
        guard(role)
        return {"message": self._bank.ignore(user_id, line_id, note), **self.finance.bank(role)}

    # recurring ------------------------------------------------------------

    def create_recurring(self, role: str, user_id: str, raw: dict) -> dict:
        guard(role)
        cadence = str(raw.get("cadence") or "")
        if cadence not in CADENCES:
            raise InvoicingRejected("Choose weekly, monthly or quarterly")
        if not raw.get("contact_id"):
            raise InvoicingRejected("Choose a customer")
        net_days = int(raw.get("net_days") if raw.get("net_days") is not None else 14)
        if net_days < 0 or net_days > 120:
            raise InvoicingRejected("Payment terms must be 0 to 120 days")
        fields = {
            "contact_id": str(raw["contact_id"]), "title": _text(raw.get("title"), "A description", 1, 160), "amount": _amount(raw.get("amount")),
            "cadence": cadence, "next_on": _day(raw.get("start_on"), "Start date"), "net_days": net_days,
        }  # fmt: skip
        self._store.insert_recurring(fields, user_id)
        return {"message": f"Recurring invoice set up. Next one: {fields['next_on'].isoformat()}", "recurring": self.board.sources(role)["recurring"]}

    def set_recurring(self, role: str, recurring_id: str, active: bool) -> dict:
        guard(role)
        if not self._store.update_recurring(recurring_id, {"active": active}):
            raise InvoicingNotFound("Recurring invoice not found")
        return {"message": "Resumed" if active else "Paused", "recurring": self.board.sources(role)["recurring"]}

    # automations ------------------------------------------------------------

    def automations(self, role: str) -> dict:
        guard(role)
        people = self._store.people()
        automation = InvoiceAutomation(self._store, self._now, self._settings)
        stored = self._store.settings()
        return {
            "settings": self._settings,
            "people": people,
            "last_run": stored.get("last_run"),
            "items": [
                {"key": key, "label": label, "description": text, "on": self._settings[key]["on"], "status": self._status(key, automation)}
                for key, (label, text) in cfg.LABELS.items()
            ],
        }

    def _status(self, key: str, automation: InvoiceAutomation) -> str:
        if not self._settings[key]["on"]:
            return "Off"
        payables = self._store.payables()
        board = self.board
        if key == "reminders":
            return f"{len(automation.due_reminders())} reminder(s) due today"
        if key == "recurring":
            active = [item for item in self._store.recurring() if item["active"]]
            return f"{len(active)} active schedule(s)" + (f", next on {min(i['next_on'] for i in active).isoformat()}" if active else "")
        if key == "routing":
            return f"{sum(1 for p in payables if p['status'] == 'awaiting_approval')} waiting for approval"
        if key == "matching":
            matched = sum(1 for p in payables if p.get("spend_record_id"))
            return f"{matched} matched, {sum(1 for p in payables if not p.get('spend_record_id') and p['status'] != 'paid')} unmatched"
        if key == "flagging":
            return f"{sum(1 for row in board.payables('owner')['items'] if row['flags'])} supplier invoice(s) flagged"
        if key == "reconcile":
            return f"{len(self._store.unmatched_payments())} payment(s) waiting for a match"
        return "On: paste or upload supplier invoice text on the Supplier tab"

    def save_automations(self, role: str, raw: dict) -> dict:
        guard(role)
        people_ids = {str(person["id"]) for person in self._store.people()}
        current = self._store.settings()
        updated = cfg.clean_save(raw, current, people_ids)
        self._store.save_settings({**updated, "last_run": current.get("last_run")})
        self._settings = updated
        return self.automations(role)

    def run_automations(self, role: str) -> dict:
        guard(role)
        result = InvoiceAutomation(self._store, self._now, self._settings).run()
        self._store.save_settings({**self._settings, "last_run": result})
        return {"message": self._run_message(result), "result": result, **self.automations(role)}

    @staticmethod
    def _run_message(result: dict) -> str:
        parts = [
            f"{result['reminders']} reminder(s) queued",
            f"{result['recurring_created']} recurring invoice(s) created",
            f"{result['routed']} routed for approval",
            f"{result['matched']} matched to a PO",
            f"{result['reconciled']} payment(s) reconciled",
        ]
        return "Ran now: " + ", ".join(parts)
