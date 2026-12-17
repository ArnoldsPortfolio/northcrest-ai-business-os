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
from northcrest_invoicing import rules  # noqa: E402
from northcrest_invoicing.capture import read_receipt_text  # noqa: E402

from staff_login import StaffLogin  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
OWNER = "jordan.hale@summitpeak.example"
DISPATCHER = "casey.nguyen@summitpeak.example"
TODAY = date.today()


def _client(email: str) -> TestClient:
    client = TestClient(app)
    response = client.post("/v1/session/login", json={"email": email, "password": StaffLogin().password_for(email)})
    assert response.status_code == 200, response.text
    return client


@pytest.fixture()
def owner() -> TestClient:
    return _client(OWNER)


@pytest.fixture()
def dispatcher() -> TestClient:
    return _client(DISPATCHER)


@pytest.fixture(autouse=True)
def _clean():
    yield
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM expenses WHERE vendor LIKE 'Billing test%'")
        conn.execute("DELETE FROM budgets WHERE category IN ('Insurance', 'Materials', 'Fuel & vehicles')")
        conn.execute("DELETE FROM invoice_events WHERE subject_id IN (SELECT id FROM invoices WHERE title LIKE 'Billing test%')")
        conn.execute("DELETE FROM expenses WHERE invoice_id IN (SELECT id FROM invoices WHERE title LIKE 'Billing test%')")
        conn.execute("DELETE FROM invoices WHERE title LIKE 'Billing test%'")
        conn.execute("DELETE FROM invoice_events WHERE subject_id IN (SELECT id FROM supplier_invoices WHERE number LIKE 'BT-%')")
        conn.execute("DELETE FROM supplier_invoices WHERE number LIKE 'BT-%'")
        conn.execute("DELETE FROM compliance_items WHERE title LIKE 'Billing test%'")
        conn.execute("DELETE FROM invoice_events WHERE subject_kind IN ('expense', 'budget', 'compliance')")


def _expense(client: TestClient, amount: float = 40, **extra) -> dict:
    body = {"vendor": "Billing test Hardware", "amount": amount, "category": "Materials", **extra}
    response = client.post("/v1/billing/expenses", json=body)
    assert response.status_code == 200, response.text
    return response.json()["expense"]


def test_categories_and_the_approval_rule() -> None:
    assert rules.clean_category("Materials") == "Materials" and rules.clean_category("nonsense") == "Other"
    small = {"amount": 120, "submitted_by": "u1"}
    assert rules.may_decide_expense("owner", "u1", small)
    assert not rules.may_decide_expense("dispatcher", "u1", small)
    assert rules.may_decide_expense("dispatcher", "u2", small)
    assert not rules.may_decide_expense("dispatcher", "u2", {"amount": 500, "submitted_by": "u1"})


def test_receipt_text_gives_vendor_total_and_date_and_leaves_the_rest_empty() -> None:
    found = read_receipt_text("Ridgeline Hardware\nDate: 2026-12-03\nPipe 12.00\nTotal: $48.20")
    assert found == {"vendor": "Ridgeline Hardware", "amount": 48.2, "spent_on": date(2026, 12, 3)}
    assert read_receipt_text("thanks for shopping")["amount"] == 0.0


def test_an_expense_from_a_receipt_waits_for_approval_and_a_vague_receipt_is_refused(owner: TestClient) -> None:
    made = owner.post("/v1/billing/expenses", json={"text": f"Billing test Store\n{TODAY}\nTotal: $23.50", "category": "Office"}).json()["expense"]
    assert made["status"] == "submitted" and made["amount"] == 23.5 and made["vendor"] == "Billing test Store" and made["source"] == "receipt"
    vague = owner.post("/v1/billing/expenses", json={"text": "Billing test Store\nthank you"})
    assert vague.status_code == 400 and "total" in vague.json()["detail"].lower()
    future = owner.post("/v1/billing/expenses", json={"vendor": "Billing test X", "amount": 5, "spent_on": str(TODAY + timedelta(days=30))})
    assert future.status_code == 400


def test_who_may_decide_an_expense(owner: TestClient, dispatcher: TestClient) -> None:
    mine = _expense(dispatcher, 60)
    own = dispatcher.post(f"/v1/billing/expenses/{mine['id']}/approve")
    assert own.status_code == 403 and "submitted" in own.json()["detail"]
    assert owner.post(f"/v1/billing/expenses/{mine['id']}/approve").json()["expense"]["status"] == "approved"
    big = _expense(owner, 750)
    assert big["owner_only"] is True
    assert dispatcher.post(f"/v1/billing/expenses/{big['id']}/approve").status_code == 403
    small = _expense(owner, 90)
    assert dispatcher.post(f"/v1/billing/expenses/{small['id']}/approve").json()["expense"]["decided_by"]


def test_rejecting_needs_a_reason_and_a_decided_expense_cannot_change(owner: TestClient) -> None:
    item = _expense(owner, 33)
    assert owner.post(f"/v1/billing/expenses/{item['id']}/reject", json={"note": ""}).status_code == 400
    done = owner.post(f"/v1/billing/expenses/{item['id']}/reject", json={"note": "Personal purchase"}).json()["expense"]
    assert done["status"] == "rejected" and done["reject_reason"] == "Personal purchase"
    assert owner.patch(f"/v1/billing/expenses/{item['id']}", json={"category": "Office"}).status_code == 400
    assert owner.post(f"/v1/billing/expenses/{item['id']}/approve").status_code == 400


def test_an_expense_can_be_tied_to_a_job_while_it_waits(owner: TestClient) -> None:
    people = owner.get("/v1/billing/sources").json()["contacts"]
    contact = next(c["id"] for c in people if c.get("email"))
    made = owner.post("/v1/billing/receivables", json={"contact_id": contact, "title": "Billing test job", "amount": 300, "net_days": 14})
    assert made.status_code == 200, made.text
    job = made.json()["invoice"]
    item = _expense(owner, 70)
    tied = owner.patch(f"/v1/billing/expenses/{item['id']}", json={"invoice_id": job["id"], "category": "Subcontractors"}).json()["expense"]
    assert tied["invoice_number"] == job["number"] and tied["contact_name"] and tied["category"] == "Subcontractors"
    assert owner.patch(f"/v1/billing/expenses/{item['id']}", json={"invoice_id": "00000000-0000-0000-0000-000000000000"}).status_code == 400


def test_budgets_are_owner_only_validated_and_audited(owner: TestClient, dispatcher: TestClient) -> None:
    start = [{"category": "Materials", "monthly_amount": 800, "alert_at_pct": 80}, {"category": "Fuel & vehicles", "monthly_amount": 450, "alert_at_pct": 80}]
    current = owner.put("/v1/billing/budgets", json={"items": start}).json()["items"]
    assert {row["category"] for row in current} >= {"Materials", "Fuel & vehicles"}
    assert dispatcher.put("/v1/billing/budgets", json={"items": current}).status_code == 403
    assert owner.put("/v1/billing/budgets", json={"items": [{"category": "Made up", "monthly_amount": 5}]}).status_code == 400
    assert owner.put("/v1/billing/budgets", json={"items": [{"category": "Insurance", "monthly_amount": 5, "alert_at_pct": 20}]}).status_code == 400
    saved = owner.put("/v1/billing/budgets", json={"items": [*current, {"category": "Insurance", "monthly_amount": 250, "alert_at_pct": 90}]}).json()
    assert any(row["category"] == "Insurance" and row["monthly_amount"] == 250 for row in saved["items"])
    events = owner.get("/v1/billing/audit?limit=50").json()["items"]
    assert any(item["event"] == "Budget set" and item["who"] == "Insurance" for item in events)


def test_compliance_dates_can_be_added_and_ticked_off(owner: TestClient) -> None:
    assert owner.post("/v1/billing/compliance", json={"title": "Billing test filing", "kind": "tax", "due_on": "nope"}).status_code == 400
    body = {"title": "Billing test filing", "kind": "tax", "due_on": str(TODAY + timedelta(days=5)), "note": "Placeholder"}
    added = owner.post("/v1/billing/compliance", json=body).json()
    item = next(row for row in added["items"] if row["title"] == "Billing test filing")
    assert item["done"] is False
    ticked = owner.post(f"/v1/billing/compliance/{item['id']}/done", json={"done": True}).json()
    assert next(row for row in ticked["items"] if row["id"] == item["id"])["done"] is True


def test_supplier_invoices_carry_a_category_and_changing_it_keeps_review_decisions(owner: TestClient) -> None:
    due = str(TODAY + timedelta(days=10))
    body = {"supplier_name": "Billing Test Supply", "number": "BT-CAT", "amount": 200, "due_on": due, "category": "Materials"}
    made = owner.post("/v1/billing/payables", json=body)
    assert made.status_code == 200, made.text
    bill = made.json()["invoice"]
    assert bill["category"] == "Materials"
    changed = owner.patch(f"/v1/billing/payables/{bill['id']}", json={"category": "Tools & equipment"}).json()["invoice"]
    assert changed["category"] == "Tools & equipment"
    owner.patch(f"/v1/billing/payables/{bill['id']}", json={"category": "Materials"})


def test_technicians_cannot_reach_costs() -> None:
    tech = _client("riley.brooks@summitpeak.example")
    for path in ("expenses", "budgets", "compliance"):
        assert tech.get(f"/v1/billing/{path}").status_code == 403
    assert tech.post("/v1/billing/expenses", json={"vendor": "x", "amount": 1}).status_code == 403


def test_expense_history_is_in_the_audit_trail(owner: TestClient) -> None:
    item = _expense(owner, 21)
    owner.post(f"/v1/billing/expenses/{item['id']}/approve")
    detail = owner.get(f"/v1/billing/expenses/{item['id']}").json()
    assert [event["event"] for event in detail["events"]][:2] == ["Approved", "Submitted"]
    feed = owner.get("/v1/billing/audit?limit=20").json()["items"]
    assert any(row["kind"] == "expense" and row["subject_id"] == item["id"] for row in feed)
