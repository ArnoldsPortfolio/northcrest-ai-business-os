"""Optional automations. Each runs only when switched on, records what it did, and sends anything uncertain to review."""

from datetime import date, datetime, timedelta

from northcrest_invoicing import rules
from northcrest_invoicing.board import OPEN_CUSTOMER
from northcrest_invoicing.errors import InvoicingRejected
from northcrest_invoicing.payable_actions import PayableActions
from northcrest_invoicing.receivable_actions import ReceivableActions

_REMIND_STATES = ("sent", "viewed", "partially_paid", "overdue")


class InvoiceAutomation:
    def __init__(self, store, now: datetime, settings: dict) -> None:
        self._store = store
        self._now = now
        self._today = now.date()
        self._settings = settings
        self._customers = ReceivableActions(store, now)
        self._suppliers = PayableActions(store, now, settings)

    def run(self) -> dict:
        result = {
            "reminders": self._reminders(),
            "recurring_created": self._recurring(),
            "routed": self._routing(),
            "matched": self._matching(),
            "reconciled": self._reconcile(),
        }
        result["ran_at"] = self._now.isoformat()
        return result

    # reminders -------------------------------------------------------------

    def due_reminders(self) -> list[dict]:
        """Invoices owed a reminder today. Paid, draft, disputed and switched-off invoices never appear."""
        cfg = self._settings["reminders"]
        if not cfg["on"]:
            return []
        due = []
        for inv in self._store.receivables():
            if not self._remindable(inv):
                continue
            offset = (self._today - inv["due_on"]).days
            if offset in cfg["after_days"] or (offset <= 0 and -offset in cfg["before_days"]):
                due.append(inv)
        return due

    def _remindable(self, inv: dict) -> bool:
        if rules.receivable_state(inv, self._today) not in _REMIND_STATES or not inv.get("reminders_on") or inv.get("due_on") is None:
            return False
        if rules.money(inv["balance_amount"]) <= 0 or not inv.get("contact_email"):
            return False
        last = inv.get("last_reminder_at")
        return last is None or last.date() != self._today

    def _reminders(self) -> int:
        sent = 0
        for inv in self.due_reminders():
            try:
                self._customers.remind(None, str(inv["id"]), automated=True)
                sent += 1
            except InvoicingRejected:
                continue
        return sent

    # recurring -------------------------------------------------------------

    def _recurring(self) -> int:
        if not self._settings["recurring"]["on"]:
            return 0
        created = 0
        for item in self._store.recurring():
            if not item["active"]:
                continue
            created += self._catch_up(item)
        return created

    def _catch_up(self, item: dict) -> int:
        made, when = 0, item["next_on"]
        while when <= self._today and made < 12:
            invoice_id = self._create_recurring(item, when)
            self._store.add_event("customer", invoice_id, "Created", f"Draft created from the {item['cadence']} schedule.", None, True)
            when = rules.next_run(when, item["cadence"])
            made += 1
        if made:
            self._store.update_recurring(str(item["id"]), {"next_on": when})
        return made

    def _create_recurring(self, item: dict, when: date) -> str:
        amount = rules.money(item["amount"])
        invoice_id = self._store.insert_receivable(
            {
                "number": self._store.next_number("INV"), "title": item["title"], "status": "draft", "total_amount": amount, "balance_amount": amount,
                "due_on": when + timedelta(days=int(item["net_days"])), "issued_on": when,
                "contact_id": str(item["contact_id"]), "recurring_id": str(item["id"]),
            }
        )  # fmt: skip
        return invoice_id

    # suppliers ---------------------------------------------------------------

    def _routing(self) -> int:
        if not self._settings["routing"]["on"]:
            return 0
        count = 0
        for inv in self._store.payables():
            if inv["status"] == "received":
                self._suppliers.route(str(inv["id"]), None, automated=True)
                count += 1
        return count

    def _matching(self) -> int:
        if not self._settings["matching"]["on"]:
            return 0
        return sum(1 for inv in self._store.payables() if inv["status"] != "paid" and self._suppliers.auto_match(str(inv["id"]), None))

    # payments ----------------------------------------------------------------

    def _reconcile(self) -> int:
        if not self._settings["reconcile"]["on"]:
            return 0
        done = 0
        for pay in self._store.unmatched_payments():
            open_invoices = [
                i
                for i in self._store.receivables()
                if rules.receivable_state(i, self._today) in OPEN_CUSTOMER and rules.receivable_state(i, self._today) != "disputed"
            ]
            matches = rules.payment_matches(rules.money(pay["amount"]), open_invoices)
            if rules.match_verdict(matches) != "confident":
                continue
            try:
                self._customers.reconcile(None, str(pay["id"]), matches[0]["invoice_id"], automated=True)
                done += 1
            except InvoicingRejected:
                continue
        return done
