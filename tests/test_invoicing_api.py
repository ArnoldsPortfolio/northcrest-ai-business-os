import os
from datetime import date, timedelta

import psycopg
import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api.main import app  # noqa: E402

from staff_login import StaffLogin  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
OWNER = "jordan.hale@summitpeak.example"
TODAY = date.today()


@pytest.fixture()
def client() -> TestClient:
    test_client = TestClient(app)
    _login(test_client, OWNER)
    return test_client


def _login(client: TestClient, email: str) -> None:
    response = client.post("/v1/session/login", json={"email": email, "password": StaffLogin().password_for(email)})
    assert response.status_code == 200, response.text


@pytest.fixture(autouse=True)
def _clean():
    yield
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM payments WHERE note LIKE 'Billing test%' OR invoice_id IN (SELECT id FROM invoices WHERE title LIKE 'Billing test%')")
        conn.execute("DELETE FROM invoice_events WHERE subject_id IN (SELECT id FROM invoices WHERE title LIKE 'Billing test%')")
        conn.execute("DELETE FROM invoice_events WHERE subject_id IN (SELECT id FROM supplier_invoices WHERE number LIKE 'BT-%')")
        conn.execute("DELETE FROM invoices WHERE title LIKE 'Billing test%'")
        conn.execute("DELETE FROM supplier_invoices WHERE number LIKE 'BT-%'")
        conn.execute("DELETE FROM recurring_invoices WHERE title LIKE 'Billing test%'")
        conn.execute("DELETE FROM invoice_settings")


def _customer(client: TestClient) -> str:
    people = client.get("/v1/billing/sources").json()["contacts"]
    return next(c["id"] for c in people if c.get("email"))


def _new_invoice(client: TestClient, amount: float = 300, net_days: int = 14, **extra) -> dict:
    body = {"contact_id": _customer(client), "title": "Billing test job", "amount": amount, "net_days": net_days, **extra}
    response = client.post("/v1/billing/receivables", json=body)
    assert response.status_code == 200, response.text
    return response.json()["invoice"]


def _supplier(client: TestClient, **fields) -> dict:
    body = {"supplier_name": "Billing Test Supply", "number": "BT-1", "amount": 200, "due_on": str(TODAY + timedelta(days=10)), **fields}
    response = client.post("/v1/billing/payables", json=body)
    assert response.status_code == 200, response.text
    return response.json()["invoice"]


def test_technicians_and_admins_do_not_see_invoices() -> None:
    other = TestClient(app)
    _login(other, "riley.brooks@summitpeak.example")
    assert other.get("/v1/billing/dashboard").status_code == 403


def test_dashboard_cards_distinguish_unpaid_partial_and_expected(client: TestClient) -> None:
    cards = client.get("/v1/billing/dashboard").json()["cards"]
    assert set(cards) == {"outstanding", "overdue", "due_soon", "payables_due", "needs_attention"}
    out = cards["outstanding"]
    assert out["invoiced"] >= out["amount"] and out["paid"] >= 0
    assert round(out["invoiced"] - out["paid"], 2) == out["amount"]
    assert cards["needs_attention"]["count"] >= 1
    rows = client.get("/v1/billing/receivables").json()["items"]
    overdue = [row for row in rows if row["days_overdue"] > 0 and row["state"] not in ("draft", "paid")]
    assert round(sum(row["balance"] for row in overdue), 2) == cards["overdue"]["amount"]


def test_create_send_and_get_paid_in_steps(client: TestClient) -> None:
    draft = _new_invoice(client, 300)
    assert draft["state"] == "draft" and draft["next_action"]["key"] == "send"
    sent = client.post(f"/v1/billing/receivables/{draft['id']}/send", json={"online_payment": True}).json()["invoice"]
    assert sent["state"] == "sent" and sent["pay_link"]
    deposit = client.post(f"/v1/billing/receivables/{draft['id']}/payments", json={"amount": 100, "kind": "deposit", "method": "card"}).json()
    assert deposit["invoice"]["state"] == "partially_paid" and deposit["invoice"]["balance"] == 200
    too_much = client.post(f"/v1/billing/receivables/{draft['id']}/payments", json={"amount": 500, "kind": "final", "method": "card"})
    assert too_much.status_code == 400
    final = client.post(f"/v1/billing/receivables/{draft['id']}/payments", json={"amount": 200, "kind": "final", "method": "bank"}).json()["invoice"]
    assert final["state"] == "paid" and final["balance"] == 0 and final["reminders_on"] is False
    assert client.post(f"/v1/billing/receivables/{draft['id']}/remind").status_code == 400
    assert [p["kind"] for p in final["payments"]] == ["final", "deposit"]


def test_an_invoice_can_be_made_from_an_estimate(client: TestClient) -> None:
    quote = client.get("/v1/billing/sources").json()["quotes"]
    assert quote, "the demo has an accepted estimate"
    response = client.post("/v1/billing/receivables", json={"quote_id": quote[0]["id"], "send_now": True, "online_payment": False})
    assert response.status_code == 200, response.text
    invoice = response.json()["invoice"]
    assert invoice["state"] == "sent" and invoice["total"] == quote[0]["total_amount"]
    quotes_after = client.get("/v1/billing/sources").json()["quotes"]
    assert all(item["id"] != quote[0]["id"] for item in quotes_after)
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM invoice_events WHERE subject_id = %s", (invoice["id"],))
        conn.execute("DELETE FROM invoices WHERE id = %s", (invoice["id"],))


def test_a_dispute_pauses_reminders_and_needs_a_person_to_resolve(client: TestClient) -> None:
    invoice = _new_invoice(client, 250)
    client.post(f"/v1/billing/receivables/{invoice['id']}/send", json={})
    disputed = client.post(f"/v1/billing/receivables/{invoice['id']}/dispute", json={"reason": "Work was not finished"}).json()["invoice"]
    assert disputed["state"] == "disputed" and disputed["flags"][0]["key"] == "dispute"
    assert client.post(f"/v1/billing/receivables/{invoice['id']}/remind").status_code == 400
    final = client.post(f"/v1/billing/receivables/{invoice['id']}/payments", json={"amount": 250, "kind": "final", "method": "card"})
    assert final.status_code == 400 and "dispute" in final.json()["detail"].lower()
    assert client.post(f"/v1/billing/receivables/{invoice['id']}/resolve", json={"outcome": "keep"}).status_code == 400
    resolved = client.post(
        f"/v1/billing/receivables/{invoice['id']}/resolve", json={"outcome": "credit", "credit_amount": 50, "note": "Goodwill credit"}
    ).json()["invoice"]
    assert resolved["state"] == "sent" and resolved["balance"] == 200 and resolved["total"] == 200
    assert any(event["event"] == "Dispute resolved" for event in resolved["events"])


def test_reminders_stop_once_payment_is_recorded(client: TestClient) -> None:
    invoice = _new_invoice(client, 90, net_days=3)
    client.post(f"/v1/billing/receivables/{invoice['id']}/send", json={})
    first = client.post("/v1/billing/automations/run").json()
    assert first["result"]["reminders"] >= 1
    detail = client.get(f"/v1/billing/receivables/{invoice['id']}").json()
    assert any(event["event"] == "Reminder queued" and event["automated"] for event in detail["events"])
    client.post(f"/v1/billing/receivables/{invoice['id']}/payments", json={"amount": 90, "kind": "final", "method": "cash"})
    items = client.get("/v1/billing/automations").json()["items"]
    reminders = next(item for item in items if item["key"] == "reminders")
    after = client.get(f"/v1/billing/receivables/{invoice['id']}").json()
    assert after["state"] == "paid" and after["reminders_on"] is False
    assert reminders["on"] is True
    count = len([e for e in after["events"] if e["event"] == "Reminder queued"])
    client.post("/v1/billing/automations/run")
    again = client.get(f"/v1/billing/receivables/{invoice['id']}").json()
    assert len([e for e in again["events"] if e["event"] == "Reminder queued"]) == count


def test_supplier_capture_routes_and_flags_a_duplicate(client: TestClient) -> None:
    text = f"From: Billing Test Supply\nInvoice No: BT-77\nDue date: {TODAY + timedelta(days=12)}\nTotal due: $410.00"
    first = client.post("/v1/billing/payables", json={"text": text}).json()["invoice"]
    assert first["supplier"] == "Billing Test Supply" and first["amount"] == 410 and first["status"] == "awaiting_approval" and first["source"] == "upload"
    second = client.post("/v1/billing/payables", json={"text": text}).json()["invoice"]
    assert [f["key"] for f in second["flags"]] == ["duplicate"] and second["next_action"]["key"] == "review"
    blocked = client.post(f"/v1/billing/payables/{second['id']}/approve")
    assert blocked.status_code == 400 and "duplicate" in blocked.json()["detail"].lower()
    assert client.post(f"/v1/billing/payables/{second['id']}/review", json={"flag": "duplicate", "note": ""}).status_code == 400
    cleared = client.post(f"/v1/billing/payables/{second['id']}/review", json={"flag": "duplicate", "note": "Different shipment"}).json()["invoice"]
    assert cleared["flags"] == []
    approved = client.post(f"/v1/billing/payables/{second['id']}/approve").json()["invoice"]
    assert approved["status"] == "scheduled" and approved["approved"] is True
    paid = client.post(f"/v1/billing/payables/{second['id']}/paid", json={}).json()["invoice"]
    assert paid["state"] == "paid"


def test_a_total_that_does_not_match_the_purchase_order_waits_for_review(client: TestClient) -> None:
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        tenant = conn.execute("SELECT tenant_id FROM users WHERE email = %s", (OWNER,)).fetchone()[0]
        conn.execute(
            "INSERT INTO spend_records (tenant_id, kind, supplier_name, number, amount) VALUES (%s, 'purchase_order', 'Billing Test Supply', 'BT-PO-1', 100)",
            (tenant,),
        )
    try:
        invoice = _supplier(client, number="BT-2", amount=130, po_number="BT-PO-1")
        assert invoice["matched_to"] == "PO BT-PO-1"
        assert [f["key"] for f in invoice["flags"]] == ["mismatch"]
        assert client.post(f"/v1/billing/payables/{invoice['id']}/approve").status_code == 400
        accepted = client.post(f"/v1/billing/payables/{invoice['id']}/review", json={"flag": "mismatch", "note": "Freight added"}).json()["invoice"]
        assert accepted["flags"] == []
    finally:
        with psycopg.connect(MIGRATE, autocommit=True) as conn:
            conn.execute("DELETE FROM supplier_invoices WHERE number LIKE 'BT-%'")
            conn.execute("DELETE FROM spend_records WHERE number = 'BT-PO-1'")


def test_missing_fields_must_be_filled_not_dismissed(client: TestClient) -> None:
    invoice = _supplier(client, number="", amount=50)
    assert invoice["flags"][0]["key"] == "missing_info" and invoice["next_action"]["key"] == "fix"
    assert client.post(f"/v1/billing/payables/{invoice['id']}/review", json={"flag": "missing_info", "note": "ok"}).status_code == 400
    fixed = client.patch(f"/v1/billing/payables/{invoice['id']}", json={"number": "BT-3"}).json()["invoice"]
    assert fixed["flags"] == []


def test_blocking_stops_payment_until_resolved(client: TestClient) -> None:
    invoice = _supplier(client, number="BT-4")
    blocked = client.post(f"/v1/billing/payables/{invoice['id']}/block", json={"reason": "Wrong address"}).json()["invoice"]
    assert blocked["state"] == "blocked" and any(f["key"] == "blocked" for f in blocked["flags"])
    assert client.post(f"/v1/billing/payables/{invoice['id']}/paid", json={}).status_code == 400
    back = client.post(f"/v1/billing/payables/{invoice['id']}/unblock", json={"note": "Credit memo received"}).json()["invoice"]
    assert back["status"] == "awaiting_approval"


def test_an_unmatched_payment_is_reconciled_only_by_a_person_unless_the_match_is_confident(client: TestClient) -> None:
    invoice = _new_invoice(client, 777.77)
    client.post(f"/v1/billing/receivables/{invoice['id']}/send", json={})
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        tenant = conn.execute("SELECT tenant_id FROM users WHERE email = %s", (OWNER,)).fetchone()[0]
        payment = conn.execute(
            "INSERT INTO payments (tenant_id, amount, status, note) VALUES (%s, 777.77, 'succeeded', 'Billing test bank line') RETURNING id", (tenant,)
        ).fetchone()[0]
    queue = client.get("/v1/billing/review").json()["items"]
    item = next(row for row in queue if row["id"] == str(payment))
    assert item["suggestion"]["verdict"] == "confident"
    client.post("/v1/billing/automations/run")
    still = next(row for row in client.get("/v1/billing/review").json()["items"] if row["id"] == str(payment))
    assert still["reason"] == "unmatched_payment"
    done = client.post(f"/v1/billing/payments/{payment}/reconcile", json={"invoice_id": invoice["id"]}).json()["invoice"]
    assert done["state"] == "paid"
    assert all(row["id"] != str(payment) for row in client.get("/v1/billing/review").json()["items"])


def test_confident_payments_are_reconciled_when_the_automation_is_on(client: TestClient) -> None:
    invoice = _new_invoice(client, 654.32)
    client.post(f"/v1/billing/receivables/{invoice['id']}/send", json={})
    saved = client.put("/v1/billing/automations", json={"reconcile": {"on": True}})
    assert saved.status_code == 200
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        tenant = conn.execute("SELECT tenant_id FROM users WHERE email = %s", (OWNER,)).fetchone()[0]
        conn.execute("INSERT INTO payments (tenant_id, amount, status, note) VALUES (%s, 654.32, 'succeeded', 'Billing test auto')", (tenant,))
    result = client.post("/v1/billing/automations/run").json()["result"]
    assert result["reconciled"] >= 1
    assert client.get(f"/v1/billing/receivables/{invoice['id']}").json()["state"] == "paid"


def test_recurring_invoices_are_created_as_drafts_on_schedule(client: TestClient) -> None:
    made = client.post(
        "/v1/billing/recurring",
        json={"contact_id": _customer(client), "title": "Billing test plan", "amount": 59, "cadence": "monthly", "start_on": str(TODAY), "net_days": 10},
    )
    assert made.status_code == 200, made.text
    result = client.post("/v1/billing/automations/run").json()["result"]
    assert result["recurring_created"] >= 1
    rows = [row for row in client.get("/v1/billing/receivables").json()["items"] if row["title"] == "Billing test plan"]
    assert len(rows) == 1 and rows[0]["state"] == "draft"
    plan = next(item for item in client.get("/v1/billing/sources").json()["recurring"] if item["title"] == "Billing test plan")
    assert plan["next_on"] > str(TODAY)


def test_cash_timeline_keeps_invoiced_paid_and_expected_apart(client: TestClient) -> None:
    cash = client.get("/v1/billing/cash", params={"days": 30}).json()
    assert {"overdue", "days", "totals", "from", "to"} <= set(cash)
    day = cash["days"][0]
    assert set(day["incoming"]) == {"invoiced", "paid", "expected", "items"}
    expected_from_items = sum(item["amount"] for d in cash["days"] for item in d["incoming"]["items"]) + sum(
        item["amount"] for item in cash["overdue"]["incoming"]["items"]
    )
    assert round(expected_from_items, 2) == cash["totals"]["incoming_expected"]


def test_automation_settings_are_validated(client: TestClient) -> None:
    assert client.put("/v1/billing/automations", json={"reminders": {"after_days": [1, 2, 3, 4, 5, 6, 7]}}).status_code == 400
    assert client.put("/v1/billing/automations", json={"routing": {"approver_user_id": "00000000-0000-0000-0000-000000000000"}}).status_code == 400
    ok = client.put("/v1/billing/automations", json={"reminders": {"on": False}}).json()
    assert next(item for item in ok["items"] if item["key"] == "reminders")["status"] == "Off"


def test_rows_carry_the_dates_the_insights_need(client: TestClient) -> None:
    invoice = _new_invoice(client, 60)
    client.post(f"/v1/billing/receivables/{invoice['id']}/send", json={})
    client.post(f"/v1/billing/receivables/{invoice['id']}/payments", json={"amount": 60, "kind": "final", "method": "cash"})
    row = next(item for item in client.get("/v1/billing/receivables").json()["items"] if item["id"] == invoice["id"])
    assert row["state"] == "paid" and row["issued_on"] and row["due_on"] and row["paid_on"] == TODAY.isoformat()
    bills = client.get("/v1/billing/payables").json()["items"]
    assert all("received_on" in bill for bill in bills)


def test_audit_history_lists_who_did_what_and_is_closed_to_technicians(client: TestClient) -> None:
    invoice = _new_invoice(client, 75)
    client.post(f"/v1/billing/receivables/{invoice['id']}/send", json={})
    items = client.get("/v1/billing/audit?limit=20").json()["items"]
    mine = [item for item in items if item["subject_id"] == invoice["id"]]
    assert {item["event"] for item in mine} >= {"Created", "Sent"}
    assert all(item["kind"] == "customer" and item["actor"] for item in mine)
    other = TestClient(app)
    _login(other, "riley.brooks@summitpeak.example")
    assert other.get("/v1/billing/audit").status_code == 403
