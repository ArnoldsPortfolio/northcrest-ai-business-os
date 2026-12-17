from datetime import date, datetime, timezone

from northcrest_invoicing import rules
from northcrest_invoicing.capture import read_invoice_text

TODAY = date(2031, 3, 12)


def _inv(**over) -> dict:
    base = {"id": "a", "status": "sent", "total_amount": 100, "balance_amount": 100, "due_on": date(2031, 3, 30), "contact_id": "c", "viewed_at": None}
    return {**base, **over}


def test_overdue_is_worked_out_from_the_due_date() -> None:
    assert rules.receivable_state(_inv(), TODAY) == "sent"
    assert rules.receivable_state(_inv(viewed_at=datetime.now(timezone.utc)), TODAY) == "viewed"
    assert rules.receivable_state(_inv(due_on=date(2031, 3, 1)), TODAY) == "overdue"
    assert rules.days_overdue(_inv(due_on=date(2031, 3, 1)), TODAY) == 11
    assert rules.receivable_state(_inv(balance_amount=40), TODAY) == "partially_paid"
    assert rules.receivable_state(_inv(balance_amount=0), TODAY) == "paid"
    assert rules.receivable_state(_inv(status="draft"), TODAY) == "draft"
    assert rules.receivable_state(_inv(status="day_7"), TODAY) == "sent"


def test_a_dispute_is_never_hidden_by_the_due_date() -> None:
    inv = _inv(status="disputed", due_on=date(2031, 3, 1), dispute_reason="Wrong hours")
    assert rules.receivable_state(inv, TODAY) == "disputed"
    assert [flag["key"] for flag in rules.receivable_flags(inv, TODAY)] == ["dispute"]
    assert rules.receivable_next_action(inv, TODAY)["key"] == "resolve"


def test_customer_flags_and_next_actions() -> None:
    assert rules.receivable_next_action(_inv(status="draft"), TODAY)["key"] == "send"
    assert rules.receivable_next_action(_inv(due_on=date(2031, 3, 1)), TODAY)["key"] == "remind"
    assert rules.receivable_next_action(_inv(due_on=None), TODAY)["key"] == "fix"
    failed = _inv(failed_payments=1)
    assert [flag["key"] for flag in rules.receivable_flags(failed, TODAY)] == ["failed_payment"]
    assert rules.due_soon(_inv(due_on=date(2031, 3, 15)), TODAY) is True
    assert rules.due_soon(_inv(due_on=date(2031, 4, 15)), TODAY) is False


def _payable(**over) -> dict:
    base = {
        "id": "p1", "supplier_name": "Cascade Supply Co.", "number": "INV-1", "amount": 100, "due_on": date(2031, 3, 20), "received_on": date(2031, 3, 5),
        "created_at": datetime(2031, 3, 5, tzinfo=timezone.utc), "status": "awaiting_approval", "approved_at": None, "cleared_flags": [],
        "spend_record_id": None, "po_number": "",
    }  # fmt: skip
    return {**base, **over}


def test_only_the_later_invoice_is_the_duplicate() -> None:
    first = _payable()
    second = _payable(id="p2", created_at=datetime(2031, 3, 6, tzinfo=timezone.utc))
    assert rules.payable_flags(first, [first, second], []) == []
    assert [flag["key"] for flag in rules.payable_flags(second, [first, second], [])] == ["duplicate"]
    cleared = {**second, "cleared_flags": ["duplicate"]}
    assert rules.payable_flags(cleared, [first, cleared], []) == []


def test_mismatch_and_missing_fields_are_flagged() -> None:
    spend = [{"id": "s1", "number": "PO-9", "amount": 120, "kind": "purchase_order", "supplier_name": "Cascade Supply Co."}]
    assert [f["key"] for f in rules.payable_flags(_payable(spend_record_id="s1"), [], spend)] == ["mismatch"]
    assert rules.payable_flags(_payable(spend_record_id="s1", amount=120), [], spend) == []
    assert [f["key"] for f in rules.payable_flags(_payable(po_number="PO-404"), [], spend)] == ["mismatch"]
    missing = rules.payable_flags(_payable(number="", cleared_flags=["missing_info"]), [], [])
    assert [f["key"] for f in missing] == ["missing_info"]
    assert rules.payable_next_action(_payable(number=""), missing, TODAY)["key"] == "fix"


def test_payable_states() -> None:
    assert rules.payable_state(_payable(due_on=date(2031, 3, 1)), TODAY) == "overdue"
    assert rules.payable_state(_payable(status="blocked", due_on=date(2031, 3, 1)), TODAY) == "blocked"
    assert rules.payable_state(_payable(status="paid", due_on=date(2031, 3, 1)), TODAY) == "paid"


def test_a_payment_match_is_confident_only_when_one_invoice_fits() -> None:
    invoices = [
        {"id": "1", "balance_amount": 50, "contact_name": "A"},
        {"id": "2", "balance_amount": 75, "contact_name": "B"},
        {"id": "3", "balance_amount": 75, "contact_name": "C"},
    ]
    assert rules.match_verdict(rules.payment_matches(50, invoices)) == "confident"
    assert rules.match_verdict(rules.payment_matches(75, invoices)) == "ambiguous"
    assert rules.match_verdict(rules.payment_matches(10, invoices)) == "none"


def test_capture_reads_what_it_can_and_leaves_the_rest_empty() -> None:
    text = "From: Redline Parts Wholesale\nInvoice No: RP-7781\nPO: PO-2041\nDue date: 2031-04-02\nTotal due: $1,284.50"
    found = read_invoice_text(text)
    assert found["supplier_name"] == "Redline Parts Wholesale"
    assert found["number"] == "RP-7781"
    assert found["po_number"] == "PO-2041"
    assert found["amount"] == 1284.5
    assert found["due_on"] == date(2031, 4, 2)
    assert read_invoice_text("hello")["amount"] == 0.0


def test_recurring_dates_step_by_cadence() -> None:
    assert rules.next_run(date(2031, 1, 31), "monthly") == date(2031, 2, 28)
    assert rules.next_run(date(2031, 11, 15), "quarterly") == date(2032, 2, 15)
    assert rules.next_run(date(2031, 3, 12), "weekly") == date(2031, 3, 19)
