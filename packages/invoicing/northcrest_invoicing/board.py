"""Read side of the invoice desk: dashboard totals, work queues, cash timeline, and the review queue."""

from datetime import date, timedelta

from northcrest_invoicing import rules
from northcrest_invoicing.errors import InvoicingForbidden, InvoicingNotFound
from northcrest_invoicing.rules import money

_NO_MONEY = frozenset({"technician", "admin"})
_GATING = ("missing_info", "duplicate", "mismatch")
OPEN_CUSTOMER = ("sent", "viewed", "partially_paid", "overdue", "disputed")


def _day(value):
    """A timestamp becomes its date; a date or nothing stays as it is."""
    return value.date() if hasattr(value, "date") else value


def guard(role: str) -> None:
    if role in _NO_MONEY:
        raise InvoicingForbidden("Invoices are not available for this role")


class InvoiceBoard:
    def __init__(self, store, today: date) -> None:
        self._store = store
        self._today = today

    # rows -----------------------------------------------------------------

    def receivable_row(self, inv: dict) -> dict:
        today = self._today
        state = rules.receivable_state(inv, today)
        total, balance = money(inv["total_amount"]), money(inv["balance_amount"])
        flags = rules.receivable_flags(inv, today)
        return {
            "id": str(inv["id"]),
            "number": inv.get("number") or "",
            "title": inv.get("title") or "",
            "customer": inv.get("contact_name") or "",
            "contact_id": str(inv["contact_id"]) if inv.get("contact_id") else None,
            "state": state,
            "total": total,
            "balance": balance,
            "paid": round(total - balance, 2),
            "due_on": inv.get("due_on"),
            "days_overdue": rules.days_overdue(inv, today),
            "due_soon": rules.due_soon(inv, today),
            "owner": inv.get("owner_name") or "",
            "next_action": rules.receivable_next_action(inv, today),
            "flags": flags,
            "reminders_on": bool(inv.get("reminders_on")),
            "last_reminder_at": inv.get("last_reminder_at"),
            "pay_link": inv.get("pay_link"),
            "sent_at": inv.get("sent_at"),
            "issued_on": inv.get("issued_on"),
            "paid_on": _day(inv.get("paid_at")),
        }

    def payable_row(self, inv: dict, others: list[dict], spend: list[dict]) -> dict:
        today = self._today
        gating = rules.payable_flags(inv, others, spend)
        flags = self._attention(inv, gating, today)
        state = rules.payable_state(inv, today)
        return {
            "id": str(inv["id"]),
            "supplier": inv.get("supplier_name") or "",
            "number": inv.get("number") or "",
            "amount": money(inv["amount"]),
            "due_on": inv.get("due_on"),
            "received_on": inv.get("received_on"),
            "scheduled_for": inv.get("scheduled_for"),
            "paid_on": inv.get("paid_on"),
            "state": state,
            "status": inv["status"],
            "approver": inv.get("approver_name") or "",
            "approved": inv.get("approved_at") is not None,
            "approval": "approved" if inv.get("approved_at") else ("waiting" if inv["status"] == "awaiting_approval" else "not requested"),
            "po_number": inv.get("po_number") or "",
            "matched_to": self._matched_label(inv, spend),
            "block_reason": inv.get("block_reason") or "",
            "source": inv.get("source") or "manual",
            "category": inv.get("category") or "Other",
            "discount_pct": float(inv.get("discount_pct") or 0),
            "discount_days": int(inv.get("discount_days") or 0),
            "next_action": rules.payable_next_action(inv, gating, today),
            "flags": flags,
            "due_soon": rules.payable_due_soon(inv, today),
            "days_overdue": max((today - inv["due_on"]).days, 0) if inv.get("due_on") and inv["status"] != "paid" and inv["due_on"] < today else 0,
        }

    @staticmethod
    def _matched_label(inv: dict, spend: list[dict]) -> str:
        row = next((item for item in spend if str(item["id"]) == str(inv.get("spend_record_id") or "")), None)
        return "" if row is None else f"{'PO' if row['kind'] == 'purchase_order' else 'Expense'} {row['number'] or ''}".strip()

    @staticmethod
    def _attention(inv: dict, gating: list[dict], today: date) -> list[dict]:
        flags = list(gating)
        if inv["status"] == "blocked":
            flags.append({"key": "blocked", "label": "Blocked", "detail": str(inv.get("block_reason") or "A person blocked this invoice.")})
        waiting = inv["status"] == "awaiting_approval" and rules.payable_due_soon(inv, today)
        if waiting:
            flags.append({"key": "approval_hold", "label": "Approval hold", "detail": "Payment is due soon and no one has approved it yet."})
        return [] if inv["status"] == "paid" else flags

    def _payable_rows(self) -> list[dict]:
        live = self._store.payables()
        spend = self._store.spend_records()
        return [self.payable_row(inv, live, spend) for inv in live]

    def _receivable_rows(self) -> list[dict]:
        return [self.receivable_row(inv) for inv in self._store.receivables()]

    # reads ------------------------------------------------------------------

    def receivables(self, role: str) -> dict:
        guard(role)
        return {"today": self._today, "items": self._receivable_rows()}

    def payables(self, role: str) -> dict:
        guard(role)
        return {"today": self._today, "items": self._payable_rows()}

    def receivable(self, role: str, invoice_id: str) -> dict:
        guard(role)
        inv = self._store.receivable(invoice_id)
        if inv is None:
            raise InvoicingNotFound("Invoice not found")
        row = self.receivable_row(inv)
        payments = [{**p, "amount": money(p["amount"])} for p in self._store.payments_for(invoice_id)]
        return {**row, "contact_email": inv.get("contact_email") or "", "payments": payments, "events": self._store.events_for(invoice_id)}

    def payable(self, role: str, payable_id: str) -> dict:
        guard(role)
        inv = self._store.payable(payable_id)
        if inv is None:
            raise InvoicingNotFound("Supplier invoice not found")
        live, spend = self._store.payables(), self._store.spend_records()
        suggestions = [row for row in spend if row["supplier_name"].lower() == str(inv["supplier_name"]).lower()]
        row = self.payable_row(inv, live, spend)
        spend_rows = [{**s, "amount": money(s["amount"])} for s in suggestions]
        return {**row, "notes": inv.get("notes") or "", "events": self._store.events_for(payable_id), "match_options": spend_rows}

    def audit(self, role: str, limit: int = 100) -> dict:
        guard(role)
        return {"items": self._store.recent_events(max(1, min(limit, 300)))}

    def sources(self, role: str) -> dict:
        guard(role)
        quotes = [{**q, "total_amount": money(q["total_amount"])} for q in self._store.billable_quotes()]
        return {"contacts": self._store.contacts(), "quotes": quotes, "people": self._store.people(), "recurring": self._recurring_rows()}

    def _recurring_rows(self) -> list[dict]:
        return [{**row, "amount": money(row["amount"])} for row in self._store.recurring()]

    # dashboard ----------------------------------------------------------------

    def dashboard(self, role: str) -> dict:
        guard(role)
        today = self._today
        receivables, payables = self._receivable_rows(), self._payable_rows()
        queue = self._review_items(receivables, payables)
        return {
            "today": today,
            "cards": self._cards(receivables, payables, queue),
            "focus": self._focus(receivables, payables),
            "review_count": len(queue),
            "cash": self._cash_window(receivables, payables, 14),
        }

    def _cards(self, receivables: list[dict], payables: list[dict], queue: list[dict]) -> dict:
        today = self._today
        open_rows = [row for row in receivables if row["state"] in OPEN_CUSTOMER]
        overdue = [row for row in open_rows if row["days_overdue"] > 0]
        soon = [row for row in receivables if row["due_soon"]]
        pay_soon = [row for row in payables if row["due_soon"]]
        attention = [row for row in [*receivables, *payables] if row["flags"]]
        reasons: dict[str, int] = {}
        for row in attention:
            for flag in row["flags"]:
                reasons[flag["key"]] = reasons.get(flag["key"], 0) + 1
        return {
            "outstanding": self._sum(open_rows, "balance")
            | {"invoiced": round(sum(r["total"] for r in open_rows), 2), "paid": round(sum(r["paid"] for r in open_rows), 2)},
            "overdue": self._sum(overdue, "balance") | {"oldest_days": max((r["days_overdue"] for r in overdue), default=0)},
            "due_soon": self._sum(soon, "balance") | {"from": today, "to": today + timedelta(days=rules.DUE_SOON_DAYS)},
            "payables_due": self._sum(pay_soon, "amount")
            | {"overdue_amount": round(sum(r["amount"] for r in pay_soon if r["state"] == "overdue"), 2), "to": today + timedelta(days=rules.DUE_SOON_DAYS)},
            "needs_attention": {"count": len(attention), "reasons": reasons, "to_review": len(queue)},
        }

    @staticmethod
    def _sum(rows: list[dict], key: str) -> dict:
        return {"amount": round(sum(r[key] for r in rows), 2), "count": len(rows)}

    def _focus(self, receivables: list[dict], payables: list[dict]) -> list[dict]:
        items = []
        for row in receivables:
            if row["state"] == "paid" or row["next_action"]["key"] in ("none", "wait"):
                continue
            items.append(self._focus_item("customer", row, row["balance"], row["customer"] or "No customer"))
        for row in payables:
            if row["state"] == "paid" or row["next_action"]["key"] == "none":
                continue
            if row["flags"] or row["due_soon"] or row["state"] == "blocked":
                items.append(self._focus_item("supplier", row, row["amount"], row["supplier"] or "No supplier"))
        items.sort(key=lambda item: (-item["urgency"], -item["amount"]))
        return items[:8]

    @staticmethod
    def _focus_item(kind: str, row: dict, amount: float, who: str) -> dict:
        urgency = 0
        urgency += 3 if row["flags"] else 0
        urgency += 2 if row["days_overdue"] > 0 else 0
        urgency += 1 if row["due_soon"] else 0
        owner = row["owner"] if kind == "customer" else row["approver"]
        why = row["flags"][0]["label"] if row["flags"] else ("Overdue" if row["days_overdue"] > 0 else "Due soon")
        return {
            "kind": kind, "id": row["id"], "number": row["number"], "who": who, "amount": amount, "why": why,
            "due_on": row["due_on"], "owner": owner or "Unassigned", "next_action": row["next_action"], "urgency": urgency,
        }  # fmt: skip

    # cash ---------------------------------------------------------------------

    def cash(self, role: str, days: int) -> dict:
        guard(role)
        return self._cash_window(self._receivable_rows(), self._payable_rows(), max(7, min(days, 90)))

    def _cash_window(self, receivables: list[dict], payables: list[dict], days: int) -> dict:
        today = self._today
        start = today - timedelta(days=7)
        end = today + timedelta(days=days)
        buckets = {(start + timedelta(days=n)).isoformat(): self._empty_day((start + timedelta(days=n))) for n in range((end - start).days + 1)}
        overdue = {"incoming": self._empty_side(), "outgoing": self._empty_side()}
        for row in receivables:
            if row["state"] in ("draft", "paid") or row["due_on"] is None or row["balance"] <= 0:
                continue
            target = overdue["incoming"] if row["due_on"] < today else buckets.get(row["due_on"].isoformat(), {}).get("incoming")
            self._add(target, row["due_on"], row, row["balance"], row["total"], "customer")
        for row in payables:
            when = row["scheduled_for"] or row["due_on"]
            if row["state"] == "paid" or when is None:
                continue
            target = overdue["outgoing"] if when < today else buckets.get(when.isoformat(), {}).get("outgoing")
            self._add(target, when, row, row["amount"], row["amount"], "supplier")
        self._add_received(buckets, start, today)
        return {
            "today": today,
            "from": start,
            "to": end,
            "overdue": overdue,
            "days": list(buckets.values()),
            "totals": self._totals(overdue, buckets),
        }

    def _add_received(self, buckets: dict, start: date, today: date) -> None:
        for pay in self._store.paid_between(start, today):
            day = buckets.get(pay["day"].isoformat())
            if day is not None:
                day["incoming"]["paid"] = round(day["incoming"]["paid"] + money(pay["amount"]), 2)
        for inv in self._store.payables():
            paid_on = inv.get("paid_on")
            if inv["status"] == "paid" and paid_on is not None and paid_on.isoformat() in buckets:
                day = buckets[paid_on.isoformat()]
                day["outgoing"]["paid"] = round(day["outgoing"]["paid"] + money(inv["amount"]), 2)

    @staticmethod
    def _empty_side() -> dict:
        return {"invoiced": 0.0, "paid": 0.0, "expected": 0.0, "items": []}

    def _empty_day(self, day: date) -> dict:
        return {"date": day, "incoming": self._empty_side(), "outgoing": self._empty_side()}

    @staticmethod
    def _add(side: dict | None, when: date, row: dict, expected: float, invoiced: float, kind: str) -> None:
        if side is None:
            return
        held = bool(row["flags"]) or row["state"] == "disputed"
        side["expected"] = round(side["expected"] + expected, 2)
        side["invoiced"] = round(side["invoiced"] + invoiced, 2)
        side["items"].append(
            {
                "kind": kind,
                "id": row["id"],
                "label": row.get("customer") or row.get("supplier") or "",
                "number": row["number"],
                "amount": expected,
                "on": when,
                "held": held,
            }
        )

    @staticmethod
    def _totals(overdue: dict, buckets: dict) -> dict:
        days = list(buckets.values())
        incoming = sum(d["incoming"]["expected"] for d in days) + overdue["incoming"]["expected"]
        outgoing = sum(d["outgoing"]["expected"] for d in days) + overdue["outgoing"]["expected"]
        return {
            "incoming_expected": round(incoming, 2),
            "outgoing_expected": round(outgoing, 2),
            "incoming_paid": round(sum(d["incoming"]["paid"] for d in days), 2),
            "outgoing_paid": round(sum(d["outgoing"]["paid"] for d in days), 2),
            "net_expected": round(incoming - outgoing, 2),
        }

    # review -------------------------------------------------------------------

    def review(self, role: str) -> dict:
        guard(role)
        return {"items": self._review_items(self._receivable_rows(), self._payable_rows())}

    def _review_items(self, receivables: list[dict], payables: list[dict]) -> list[dict]:
        items = []
        for row in receivables:
            items.extend(self._review_rows("customer", row, row["balance"], row["customer"]))
        for row in payables:
            items.extend(self._review_rows("supplier", row, row["amount"], row["supplier"]))
        items.extend(self._payment_items())
        return items

    @staticmethod
    def _review_rows(kind: str, row: dict, amount: float, who: str) -> list[dict]:
        keys = ("dispute", "failed_payment", "missing_info", "duplicate", "mismatch", "blocked")
        owner = row.get("owner") if kind == "customer" else row.get("approver")
        return [
            {
                "kind": kind, "id": row["id"], "number": row["number"], "who": who or "Unknown", "amount": amount,
                "reason": flag["key"], "label": flag["label"], "detail": flag["detail"], "owner": owner or "Unassigned", "suggestion": None,
            }
            for flag in row["flags"]
            if flag["key"] in keys
        ]  # fmt: skip

    def _payment_items(self) -> list[dict]:
        open_invoices = [inv for inv in self._store.receivables() if rules.receivable_state(inv, self._today) in OPEN_CUSTOMER]
        items = []
        for pay in self._store.unmatched_payments():
            matches = rules.payment_matches(money(pay["amount"]), open_invoices)
            verdict = rules.match_verdict(matches)
            detail = {
                "confident": "One open invoice has exactly this balance. Confirm it to apply the payment.",
                "ambiguous": f"{len(matches)} open invoices have this balance. Pick the right one.",
                "none": "No open invoice has this balance. Pick one or leave it unmatched.",
            }[verdict]
            items.append(
                {
                    "kind": "payment", "id": str(pay["id"]), "number": "", "who": "Payment received", "amount": money(pay["amount"]),
                    "reason": "unmatched_payment", "label": "Payment needs a match", "detail": detail, "owner": "Unassigned",
                    "suggestion": {"verdict": verdict, "matches": matches, "received_on": pay["received_on"], "open": self._open_options(open_invoices)},
                }
            )  # fmt: skip
        return items

    @staticmethod
    def _open_options(invoices: list[dict]) -> list[dict]:
        return [
            {"invoice_id": str(i["id"]), "customer": i.get("contact_name") or "Unknown", "number": i.get("number") or "", "balance": money(i["balance_amount"])}
            for i in invoices
        ][:40]
