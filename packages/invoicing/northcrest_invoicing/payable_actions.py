"""Supplier invoice changes: capture, route, approve, schedule, pay, match, and the human review of flags."""

from datetime import date, datetime

from northcrest_invoicing import rules
from northcrest_invoicing.capture import read_invoice_text
from northcrest_invoicing.errors import InvoicingForbidden, InvoicingNotFound, InvoicingRejected
from northcrest_invoicing.receivable_actions import _amount, _day, _text

_FIXABLE = ("supplier_name", "number", "po_number")


class PayableActions:
    def __init__(self, store, now: datetime, settings: dict) -> None:
        self._store = store
        self._now = now
        self._today = now.date()
        self._settings = settings

    def _load(self, payable_id: str) -> dict:
        inv = self._store.payable(payable_id)
        if inv is None:
            raise InvoicingNotFound("Supplier invoice not found")
        return inv

    def _flags(self, inv: dict) -> list[dict]:
        return rules.payable_flags(inv, self._store.payables(), self._store.spend_records())

    def _require_clear(self, inv: dict, verb: str) -> None:
        blocking = self._flags(inv)
        if blocking:
            raise InvoicingRejected(f"Review the {blocking[0]['label'].lower()} before you {verb}. {blocking[0]['detail']}")

    # capture -----------------------------------------------------------------

    def capture(self, user_id: str, raw: dict) -> str:
        text = str(raw.get("text") or "")
        found = read_invoice_text(text) if text.strip() and self._settings["capture"]["on"] else {}
        fields = {
            "supplier_name": str(raw.get("supplier_name") or found.get("supplier_name") or "").strip()[:160],
            "number": str(raw.get("number") or found.get("number") or "").strip()[:80],
            "amount": self._optional_amount(raw.get("amount"), found.get("amount")),
            "due_on": self._optional_day(raw.get("due_on"), found.get("due_on")),
            "po_number": str(raw.get("po_number") or found.get("po_number") or "").strip()[:80],
            "status": "received",
            "category": rules.clean_category(raw.get("category")),
            **self._terms(raw, found),
            "source": "upload" if text.strip() else "manual",
        }
        if not any([fields["supplier_name"], fields["number"], fields["amount"]]):
            raise InvoicingRejected("Nothing could be read. Paste the invoice text or fill in the supplier, number and total.")
        payable_id = self._store.insert_payable(fields)
        detail = "Details read from the invoice text." if text.strip() else "Entered by hand."
        self._store.add_event("supplier", payable_id, "Received", detail, user_id)
        self.auto_match(payable_id, user_id)
        if self._settings["routing"]["on"]:
            self.route(payable_id, user_id, automated=True)
        return payable_id

    @staticmethod
    def _terms(raw: dict, found: dict) -> dict:
        pct = raw.get("discount_pct") if raw.get("discount_pct") is not None else found.get("discount_pct", 0)
        days = raw.get("discount_days") if raw.get("discount_days") is not None else found.get("discount_days", 0)
        return rules.clean_terms(pct, days)

    @staticmethod
    def _optional_amount(*values: object) -> float:
        for value in values:
            if value not in (None, "", 0, 0.0):
                return _amount(value)
        return 0.0

    @staticmethod
    def _optional_day(*values: object) -> date | None:
        for value in values:
            if isinstance(value, date):
                return value
            if value:
                return _day(value, "Due date")
        return None

    def update(self, user_id: str, payable_id: str, raw: dict) -> None:
        inv = self._load(payable_id)
        if inv["status"] == "paid":
            raise InvoicingRejected("A paid invoice cannot be edited")
        fields: dict = {name: str(raw[name]).strip()[:160] for name in _FIXABLE if raw.get(name) is not None}
        if raw.get("amount") is not None:
            fields["amount"] = _amount(raw["amount"])
        if raw.get("due_on"):
            fields["due_on"] = _day(raw["due_on"], "Due date")
        category = rules.clean_category(raw["category"]) if raw.get("category") is not None else None
        terms = rules.clean_terms(raw.get("discount_pct"), raw.get("discount_days")) if "discount_pct" in raw or "discount_days" in raw else None
        if not fields and category is None and terms is None:
            raise InvoicingRejected("Nothing to change")
        if fields:
            fields["cleared_flags"] = []
            self._store.update_payable(payable_id, fields)
            self._store.add_event("supplier", payable_id, "Details updated", "Earlier review decisions were reset because the details changed.", user_id)
        if terms is not None:
            self._store.update_payable(payable_id, terms)
            detail = f"{terms['discount_pct']:g}% if paid within {terms['discount_days']} days." if terms["discount_pct"] else "Early-pay terms removed."
            self._store.add_event("supplier", payable_id, "Early-pay terms set", detail, user_id)
        if category is not None and category != (inv.get("category") or "Other"):
            self._store.update_payable(payable_id, {"category": category})
            self._store.add_event("supplier", payable_id, "Category set", f"Counted as {category}.", user_id)

    # routing and approval ---------------------------------------------------

    def route(self, payable_id: str, user_id: str | None, automated: bool = False) -> str:
        inv = self._load(payable_id)
        if inv["status"] != "received":
            raise InvoicingRejected("This invoice was already sent for approval")
        routing = self._settings["routing"]
        large = rules.money(inv["amount"]) >= float(routing["large_amount"] or 0) > 0
        approver = (routing["large_approver_user_id"] if large else routing["approver_user_id"]) or routing["approver_user_id"] or user_id
        self._store.update_payable(payable_id, {"status": "awaiting_approval", "approver_user_id": approver})
        who = self._store.user_name(approver) or "an approver"
        self._store.add_event("supplier", payable_id, "Sent for approval", f"Routed to {who}.", user_id, automated)
        return f"Sent to {who} for approval"

    def approve(self, role: str, user_id: str, payable_id: str) -> str:
        inv = self._load(payable_id)
        if inv["status"] != "awaiting_approval":
            raise InvoicingRejected("Send this invoice for approval first" if inv["status"] == "received" else "This invoice is not waiting for approval")
        if role != "owner" and str(inv.get("approver_user_id") or "") != user_id:
            raise InvoicingForbidden(f"Only {inv.get('approver_name') or 'the approver'} or an owner can approve this invoice")
        self._require_clear(inv, "approve it")
        when = max(inv["due_on"], self._today) if inv.get("due_on") else self._today
        self._store.update_payable(payable_id, {"status": "scheduled", "approved_at": self._now, "approved_by": user_id, "scheduled_for": when})
        self._store.add_event("supplier", payable_id, "Approved", f"Scheduled for {when.isoformat()}.", user_id)
        return f"Approved. Payment scheduled for {when.isoformat()}"

    def schedule(self, user_id: str, payable_id: str, raw: dict) -> str:
        inv = self._load(payable_id)
        if inv.get("approved_at") is None or inv["status"] in ("paid", "blocked"):
            raise InvoicingRejected("Only an approved, unpaid invoice can be scheduled")
        self._require_clear(inv, "schedule it")
        when = _day(raw.get("scheduled_for"), "Payment date")
        if when < self._today:
            raise InvoicingRejected("Pick today or a later date")
        self._store.update_payable(payable_id, {"status": "scheduled", "scheduled_for": when})
        self._store.add_event("supplier", payable_id, "Scheduled", f"Payment set for {when.isoformat()}.", user_id)
        return f"Payment scheduled for {when.isoformat()}"

    def mark_paid(self, role: str, user_id: str, payable_id: str, raw: dict) -> str:
        inv = self._load(payable_id)
        if inv["status"] == "paid":
            raise InvoicingRejected("This invoice is already paid")
        if inv["status"] == "blocked":
            raise InvoicingRejected("This invoice is blocked. Resolve the block first.")
        if inv.get("approved_at") is None and role != "owner":
            raise InvoicingForbidden("Only an owner can mark an unapproved invoice as paid")
        self._require_clear(inv, "mark it paid")
        paid_on = _day(raw["paid_on"], "Paid date") if raw.get("paid_on") else self._today
        fields: dict = {"status": "paid", "paid_on": paid_on}
        if inv.get("approved_at") is None:
            fields |= {"approved_at": self._now, "approved_by": user_id}
        self._store.update_payable(payable_id, fields)
        self._store.add_event("supplier", payable_id, "Paid", f"Marked paid on {paid_on.isoformat()}.", user_id)
        return "Marked as paid"

    # blocks, matches, review -----------------------------------------------

    def block(self, user_id: str, payable_id: str, reason: object) -> str:
        inv = self._load(payable_id)
        if inv["status"] == "paid":
            raise InvoicingRejected("A paid invoice cannot be blocked")
        text = _text(reason, "A reason", 3, 300)
        self._store.update_payable(payable_id, {"status": "blocked", "block_reason": text})
        self._store.add_event("supplier", payable_id, "Blocked", text, user_id)
        return "Blocked. It will not be paid until you resolve it."

    def unblock(self, user_id: str, payable_id: str, note: object) -> str:
        inv = self._load(payable_id)
        if inv["status"] != "blocked":
            raise InvoicingRejected("This invoice is not blocked")
        text = _text(note, "A note", 3, 300)
        status = "scheduled" if inv.get("approved_at") else "awaiting_approval"
        self._store.update_payable(payable_id, {"status": status, "block_reason": ""})
        self._store.add_event("supplier", payable_id, "Unblocked", text, user_id)
        return "Block removed"

    def match(self, user_id: str, payable_id: str, spend_id: str | None) -> str:
        inv = self._load(payable_id)
        spend = self._store.spend_records()
        chosen = next((row for row in spend if str(row["id"]) == str(spend_id)), None) if spend_id else None
        if spend_id and chosen is None:
            raise InvoicingNotFound("That purchase order or expense was not found")
        self._store.update_payable(
            payable_id,
            {"spend_record_id": str(chosen["id"]) if chosen else None, "cleared_flags": [f for f in (inv["cleared_flags"] or []) if f != "mismatch"]},
        )
        label = f"{chosen['number'] or chosen['kind']}" if chosen else "nothing"
        self._store.add_event("supplier", payable_id, "Matched" if chosen else "Match removed", f"Matched to {label}." if chosen else "", user_id)
        return f"Matched to {label}" if chosen else "Match removed"

    def auto_match(self, payable_id: str, user_id: str | None) -> bool:
        """Match only when the PO number on the invoice is exact and appears once."""
        inv = self._load(payable_id)
        claimed = str(inv.get("po_number") or "").strip()
        if inv.get("spend_record_id") or not claimed or not self._settings["matching"]["on"]:
            return False
        found = [row for row in self._store.spend_records() if row["number"] == claimed]
        if len(found) != 1:
            return False
        self._store.update_payable(payable_id, {"spend_record_id": str(found[0]["id"])})
        self._store.add_event("supplier", payable_id, "Matched", f"Matched to {claimed} (exact number).", user_id, True)
        return True

    def resolve_flag(self, user_id: str, payable_id: str, flag: str, note: object) -> str:
        inv = self._load(payable_id)
        if flag not in ("duplicate", "mismatch"):
            raise InvoicingRejected("Only a duplicate or a mismatch can be cleared. Fix missing details by editing them.")
        if flag not in {item["key"] for item in self._flags(inv)}:
            raise InvoicingRejected("That flag is not on this invoice")
        text = _text(note, "A note explaining your decision", 3, 300)
        self._store.update_payable(payable_id, {"cleared_flags": [*(inv["cleared_flags"] or []), flag]})
        self._store.add_event("supplier", payable_id, f"Reviewed: {flag}", text, user_id)
        return "Review recorded"
