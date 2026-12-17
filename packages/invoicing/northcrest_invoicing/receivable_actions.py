"""Customer invoice changes. Each one updates the invoice and leaves a line in its history."""

import os
import secrets
from datetime import date, datetime, timedelta

from northcrest_invoicing import rules
from northcrest_invoicing.errors import InvoicingNotFound, InvoicingRejected
from northcrest_invoicing.rules import money

PAY_LINK_BASE = "https://pay.example.com/i"  # only used when PUBLIC_BASE_URL is not set
KINDS = ("deposit", "partial", "final", "payment")
METHODS = ("card", "bank", "cash", "check", "other")
_REMINDABLE = ("sent", "viewed", "partially_paid", "overdue")


def pay_link(token: str, invoice_id: str) -> str:
    """The address a customer opens. It reaches this app's pay route when PUBLIC_BASE_URL is set."""
    base = os.environ.get("PUBLIC_BASE_URL", "").strip().rstrip("/")
    return f"{base}/v1/pay/{token}" if base else f"{PAY_LINK_BASE}/{invoice_id}"


def _text(value: object, label: str, low: int, high: int) -> str:
    text = str(value or "").strip()
    if len(text) < low:
        raise InvoicingRejected(f"{label} is required")
    if len(text) > high:
        raise InvoicingRejected(f"{label} is too long")
    return text


def _amount(value: object, label: str = "Amount") -> float:
    try:
        amount = round(float(value), 2)
    except (TypeError, ValueError):
        raise InvoicingRejected(f"{label} must be a number") from None
    if amount <= 0 or amount > 10_000_000:
        raise InvoicingRejected(f"{label} must be more than 0")
    return amount


def _day(value: object, label: str) -> date:
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        raise InvoicingRejected(f"{label} must be a date") from None


class ReceivableActions:
    def __init__(self, store, now: datetime) -> None:
        self._store = store
        self._now = now
        self._today = now.date()

    def _load(self, invoice_id: str) -> dict:
        inv = self._store.receivable(invoice_id)
        if inv is None:
            raise InvoicingNotFound("Invoice not found")
        return inv

    def _state(self, inv: dict) -> str:
        return rules.receivable_state(inv, self._today)

    # create ---------------------------------------------------------------

    def create(self, user_id: str, raw: dict) -> str:
        quote = self._store.quote(str(raw["quote_id"])) if raw.get("quote_id") else None
        if raw.get("quote_id") and quote is None:
            raise InvoicingNotFound("Estimate not found")
        contact_id = str(quote["contact_id"]) if quote else str(raw.get("contact_id") or "")
        if not contact_id:
            raise InvoicingRejected("Choose a customer")
        title = _text(quote["title"] if quote else raw.get("title"), "A description", 1, 160)
        amount = money(quote["total_amount"]) if quote else _amount(raw.get("amount"))
        net_days = int(raw.get("net_days") if raw.get("net_days") is not None else 14)
        if net_days < 0 or net_days > 120:
            raise InvoicingRejected("Payment terms must be 0 to 120 days")
        invoice_id = self._store.insert_receivable(
            {
                "number": self._store.next_number("INV"), "title": title, "status": "draft", "total_amount": amount, "balance_amount": amount,
                "due_on": self._today + timedelta(days=net_days), "issued_on": self._today, "contact_id": contact_id,
                "quote_id": str(quote["id"]) if quote else None, "owner_user_id": user_id,
            }
        )  # fmt: skip
        self._store.add_event("customer", invoice_id, "Created", "Draft created from an estimate." if quote else "Draft created.", user_id)
        return invoice_id

    def update(self, user_id: str, invoice_id: str, raw: dict) -> None:
        inv = self._load(invoice_id)
        if self._state(inv) == "paid":
            raise InvoicingRejected("A paid invoice cannot be edited")
        fields: dict = {}
        if raw.get("due_on"):
            fields["due_on"] = _day(raw["due_on"], "Due date")
        if raw.get("contact_id"):
            fields["contact_id"] = str(raw["contact_id"])
        if raw.get("title") is not None:
            fields["title"] = _text(raw["title"], "A description", 1, 160)
        if raw.get("amount") is not None:
            fields.update(self._new_total(inv, _amount(raw["amount"])))
        self._store.update_receivable(invoice_id, fields)
        self._store.add_event("customer", invoice_id, "Details updated", ", ".join(sorted(fields)) or "No change", user_id)

    @staticmethod
    def _new_total(inv: dict, amount: float) -> dict:
        paid = money(inv["total_amount"]) - money(inv["balance_amount"])
        if amount < paid:
            raise InvoicingRejected("The total cannot be less than what is already paid")
        return {"total_amount": amount, "balance_amount": round(amount - paid, 2)}

    # send / remind --------------------------------------------------------

    def send(self, user_id: str, invoice_id: str, online_payment: bool) -> str:
        inv = self._load(invoice_id)
        if self._state(inv) != "draft":
            raise InvoicingRejected("Only a draft can be sent. Use a reminder for an invoice already sent.")
        missing = rules.missing_customer_fields(inv)
        if missing:
            raise InvoicingRejected("Add " + ", ".join(missing) + " before sending.")
        token = secrets.token_urlsafe(24) if online_payment else None
        link = pay_link(token, invoice_id) if token else None
        self._store.update_receivable(
            invoice_id, {"status": "sent", "sent_at": self._now, "issued_on": self._today, "pay_link": link, "pay_token": token, "reminders_on": True}
        )
        detail = "Sent with an online payment link." if link else "Sent without an online payment link."
        self._store.add_event("customer", invoice_id, "Sent", detail, user_id)
        return f"Sent {inv.get('number') or 'invoice'} to {inv.get('contact_name') or 'the customer'}"

    def remind(self, user_id: str | None, invoice_id: str, automated: bool = False) -> str:
        inv = self._load(invoice_id)
        state = self._state(inv)
        if state == "disputed":
            raise InvoicingRejected("This invoice is disputed. Resolve the dispute before sending a reminder.")
        if state not in _REMINDABLE:
            raise InvoicingRejected("Send the invoice first." if state == "draft" else "This invoice is already paid.")
        email = str(inv.get("contact_email") or "")
        if not email:
            raise InvoicingRejected("The customer has no email address. Add one on the customer record.")
        self._store.update_receivable(invoice_id, {"last_reminder_at": self._now, "reminder_count": int(inv.get("reminder_count") or 0) + 1})
        self._store.add_event("customer", invoice_id, "Reminder queued", f"Reminder for {email}.", user_id, automated)
        return f"Reminder queued for {inv.get('contact_name') or email}"

    # payments -------------------------------------------------------------

    def record_payment(self, user_id: str, invoice_id: str, raw: dict) -> str:
        inv = self._load(invoice_id)
        amount = _amount(raw.get("amount"))
        kind = str(raw.get("kind") or "payment")
        method = str(raw.get("method") or "other")
        if kind not in KINDS or method not in METHODS:
            raise InvoicingRejected("Choose a payment type and method")
        received = _day(raw["received_on"], "Received date") if raw.get("received_on") else self._today
        note = str(raw.get("note") or "").strip()[:200]
        self._store.add_payment(invoice_id, {"amount": amount, "status": "succeeded", "kind": kind, "method": method, "note": note, "received_on": received})
        return self.apply_amount(user_id, inv, amount, f"{kind.capitalize()} of ${amount:,.2f} by {method}")

    def apply_amount(self, user_id: str | None, inv: dict, amount: float, label: str, automated: bool = False) -> str:
        """Lower the balance and move the status. A payment never closes a dispute on its own."""
        state = self._state(inv)
        balance = money(inv["balance_amount"])
        if state == "paid":
            raise InvoicingRejected("This invoice is already paid")
        if amount > balance + 0.009:
            raise InvoicingRejected(f"That is more than the ${balance:,.2f} still owed")
        left = round(balance - amount, 2)
        if state == "disputed" and left <= 0:
            raise InvoicingRejected("Resolve the dispute before recording the final payment.")
        fields: dict = {"balance_amount": left}
        if left <= 0:
            fields |= {"status": "paid", "paid_at": self._now, "reminders_on": False}
        elif state != "draft" and state != "disputed":
            fields["status"] = "partially_paid"
        self._store.update_receivable(str(inv["id"]), fields)
        suffix = " Paid in full. Reminders stopped." if left <= 0 else f" ${left:,.2f} still owed."
        self._store.add_event("customer", str(inv["id"]), "Payment recorded", label + "." + suffix, user_id, automated)
        return f"Recorded ${amount:,.2f}." + suffix

    def reconcile(self, user_id: str | None, payment_id: str, invoice_id: str, automated: bool = False) -> str:
        pay = self._store.unmatched_payment(payment_id)
        if pay is None:
            raise InvoicingNotFound("That payment is already matched or missing")
        inv = self._load(invoice_id)
        message = self.apply_amount(user_id, inv, money(pay["amount"]), "Payment matched from the bank feed", automated)
        self._store.attach_payment(payment_id, invoice_id)
        self._store.add_event("payment", payment_id, "Matched", f"Applied to {inv.get('number') or 'an invoice'}.", user_id, automated)
        return message

    # disputes -------------------------------------------------------------

    def dispute(self, user_id: str, invoice_id: str, reason: object) -> str:
        inv = self._load(invoice_id)
        if self._state(inv) in ("draft", "paid"):
            raise InvoicingRejected("Only a sent invoice can be disputed")
        text = _text(reason, "A reason", 3, 500)
        self._store.update_receivable(invoice_id, {"status": "disputed", "dispute_reason": text})
        self._store.add_event("customer", invoice_id, "Disputed", text, user_id)
        return "Marked as disputed. Reminders are paused."

    def resolve_dispute(self, user_id: str, invoice_id: str, raw: dict) -> str:
        inv = self._load(invoice_id)
        if self._state(inv) != "disputed":
            raise InvoicingRejected("This invoice is not disputed")
        note = _text(raw.get("note"), "A resolution note", 3, 500)
        outcome = str(raw.get("outcome") or "")
        if outcome == "credit":
            return self._credit(user_id, inv, _amount(raw.get("credit_amount"), "Credit"), note)
        if outcome != "keep":
            raise InvoicingRejected("Choose how the dispute ended")
        status = "viewed" if inv.get("viewed_at") else "sent"
        self._store.update_receivable(str(inv["id"]), {"status": status, "dispute_reason": None})
        self._store.add_event("customer", str(inv["id"]), "Dispute resolved", f"Invoice stands. {note}", user_id)
        return "Dispute resolved. The invoice stands."

    def _credit(self, user_id: str, inv: dict, credit: float, note: str) -> str:
        balance = money(inv["balance_amount"])
        if credit > balance + 0.009:
            raise InvoicingRejected(f"The credit cannot be more than the ${balance:,.2f} still owed")
        left = round(balance - credit, 2)
        fields: dict = {"total_amount": round(money(inv["total_amount"]) - credit, 2), "balance_amount": left, "dispute_reason": None}
        fields |= {"status": "paid", "paid_at": self._now, "reminders_on": False} if left <= 0 else {"status": "sent"}
        self._store.update_receivable(str(inv["id"]), fields)
        self._store.add_event("customer", str(inv["id"]), "Dispute resolved", f"Credit of ${credit:,.2f} given. {note}", user_id)
        return f"Dispute resolved with a ${credit:,.2f} credit."

    def set_reminders(self, user_id: str, invoice_id: str, on: bool) -> str:
        self._load(invoice_id)
        self._store.update_receivable(invoice_id, {"reminders_on": bool(on)})
        self._store.add_event("customer", invoice_id, "Reminders " + ("on" if on else "off"), "", user_id)
        return "Reminders on" if on else "Reminders off"
