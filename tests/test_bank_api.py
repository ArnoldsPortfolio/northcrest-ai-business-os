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
from northcrest_invoicing import bank  # noqa: E402
from northcrest_invoicing.capture import read_discount, read_invoice_text  # noqa: E402
from northcrest_invoicing.rules import clean_terms  # noqa: E402

from staff_login import StaffLogin  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
OWNER = "jordan.hale@summitpeak.example"
TECH = "riley.brooks@summitpeak.example"
DAY = str(date.today() - timedelta(days=1))


def _client(email: str) -> TestClient:
    client = TestClient(app)
    response = client.post("/v1/session/login", json={"email": email, "password": StaffLogin().password_for(email)})
    assert response.status_code == 200, response.text
    return client


@pytest.fixture()
def owner() -> TestClient:
    return _client(OWNER)


@pytest.fixture(autouse=True)
def _clean():
    yield
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM invoice_events WHERE subject_id IN (SELECT id FROM bank_lines WHERE description LIKE 'Billing test%')")
        conn.execute("DELETE FROM bank_lines WHERE description LIKE 'Billing test%'")
        conn.execute("DELETE FROM invoice_events WHERE subject_id IN (SELECT id FROM invoices WHERE title LIKE 'Billing test%')")
        conn.execute("DELETE FROM invoices WHERE title LIKE 'Billing test%'")
        conn.execute("DELETE FROM invoice_events WHERE subject_id IN (SELECT id FROM supplier_invoices WHERE number LIKE 'BT-%')")
        conn.execute("DELETE FROM supplier_invoices WHERE number LIKE 'BT-%'")


def _invoice(client: TestClient, amount: float) -> dict:
    people = client.get("/v1/billing/sources").json()["contacts"]
    body = {"contact_id": next(c["id"] for c in people if c.get("email")), "title": "Billing test job", "amount": amount, "net_days": 14, "send_now": True}
    response = client.post("/v1/billing/receivables", json=body)
    assert response.status_code == 200, response.text
    return response.json()["invoice"]


def _import(client: TestClient, text: str) -> dict:
    response = client.post("/v1/billing/bank/import", json={"text": text})
    assert response.status_code == 200, response.text
    return response.json()


def _line(board: dict, description: str) -> dict:
    return next(row for row in board["items"] if row["description"] == description)


def test_statement_reader_handles_commas_brackets_dates_and_bad_lines() -> None:
    rows = ["Date,Description,Amount", "2026-12-10,ACH Cascade,-640.00", '12/11/2026,"Deposit, Elena","1,250.50"', "2026-12-12,Fee,(12.00)"]
    text = "\n".join([*rows, "nonsense", "2026-12-13,Nothing,0.00"])
    lines, skipped = bank.parse_statement(text)
    assert [(row["description"], row["amount"]) for row in lines] == [("ACH Cascade", -640.0), ("Deposit, Elena", 1250.5), ("Fee", -12.0)]
    assert [row["reason"] for row in skipped] == ["No date found", "The amount is zero"]


def test_a_match_needs_one_certain_answer() -> None:
    pool = [
        {"kind": "invoice", "id": "a", "sign": 1, "cents": 10000, "on": date(2026, 12, 1), "name": "Elena Marsh", "label": "A", "open": True},
        {"kind": "invoice", "id": "b", "sign": 1, "cents": 10000, "on": date(2026, 12, 1), "name": "Dana Whitfield", "label": "B", "open": True},
    ]
    line = {"posted_on": date(2026, 12, 3), "description": "Deposit", "amount": 100.0}
    assert bank.decide(line, pool, set())["record"] is None
    named = bank.decide({**line, "description": "Deposit Dana Whitfield"}, pool, set())
    assert named["record"]["id"] == "b" and "names Dana Whitfield" in named["reason"]
    assert bank.decide(line, pool[:1], {("invoice", "a")})["record"] is None
    far = bank.decide({**line, "posted_on": date(2027, 3, 1)}, pool[:1], set())
    assert far["record"] is None and "days from this line" in far["reason"]


def test_early_pay_terms_are_read_and_validated() -> None:
    assert read_discount("Terms: 2/10 net 30") == {"discount_pct": 2.0, "discount_days": 10}
    assert read_discount("Take 1.5% if paid within 15 days") == {"discount_pct": 1.5, "discount_days": 15}
    assert read_discount("Net 30")["discount_pct"] == 0
    assert read_invoice_text("From: Acme\nInvoice #A-1\nTotal: $200.00\n2/10 net 30")["discount_days"] == 10
    assert clean_terms(0, 0) == {"discount_pct": 0.0, "discount_days": 0}
    with pytest.raises(Exception, match="between 0 and 50"):
        clean_terms(60, 10)


def test_import_matches_the_certain_lines_and_skips_repeats(owner: TestClient) -> None:
    invoice = _invoice(owner, 913.37)
    text = f"{DAY}, Billing test deposit, 913.37\n{DAY}, Billing test mystery, -77.77\nbad line"
    first = _import(owner, text)
    assert first["result"]["added"] == 2 and first["result"]["matched"] == 1 and len(first["result"]["skipped"]) == 1
    matched = _line(first, "Billing test deposit")
    assert matched["status"] == "matched" and matched["match_id"] == invoice["id"] and "only open record" in matched["reason"] and not matched["by_person"]
    assert _line(first, "Billing test mystery")["status"] == "unmatched"
    again = _import(owner, text)
    assert again["result"]["added"] == 0 and again["result"]["duplicates"] == 2
    detail = owner.get(f"/v1/billing/receivables/{invoice['id']}").json()
    assert detail["state"] != "paid"


def test_two_records_with_one_amount_wait_for_a_person(owner: TestClient) -> None:
    one, two = _invoice(owner, 424.24), _invoice(owner, 424.24)
    board = _import(owner, f"{DAY}, Billing test shared amount, 424.24")
    line = _line(board, "Billing test shared amount")
    assert line["status"] == "unmatched" and "2 records have this amount" in line["reason"]
    assert {o["id"] for o in line["options"]} >= {one["id"], two["id"]}
    wrong = owner.post(f"/v1/billing/bank/{line['id']}/match", json={"kind": "bill", "record_id": one["id"]})
    assert wrong.status_code == 404
    done = owner.post(f"/v1/billing/bank/{line['id']}/match", json={"kind": "invoice", "record_id": two["id"]}).json()
    row = _line(done, "Billing test shared amount")
    assert row["status"] == "matched" and row["by_person"] and row["match_id"] == two["id"]
    assert owner.post(f"/v1/billing/bank/{line['id']}/match", json={"kind": "invoice", "record_id": one["id"]}).status_code == 400
    back = owner.post(f"/v1/billing/bank/{line['id']}/unmatch").json()
    assert _line(back, "Billing test shared amount")["status"] == "unmatched"


def test_a_line_cannot_be_ignored_without_a_reason(owner: TestClient) -> None:
    board = _import(owner, f"{DAY}, Billing test fee, -12.34")
    line = _line(board, "Billing test fee")
    assert owner.post(f"/v1/billing/bank/{line['id']}/ignore", json={"note": ""}).status_code == 400
    ignored = owner.post(f"/v1/billing/bank/{line['id']}/ignore", json={"note": "Bank fee"}).json()
    assert _line(ignored, "Billing test fee")["status"] == "ignored"
    assert ignored["summary"]["ignored"] >= 1
    events = owner.get("/v1/billing/audit?limit=60").json()["items"]
    assert any(item["kind"] == "bank" and item["event"] == "Ignored" for item in events)


def test_supplier_invoices_carry_early_pay_terms(owner: TestClient) -> None:
    text = "From: Billing Test Supply\nInvoice # BT-DISC\nTotal: $500.00\nTerms: 2/10 net 30"
    bill = owner.post("/v1/billing/payables", json={"text": text}).json()["invoice"]
    assert bill["discount_pct"] == 2 and bill["discount_days"] == 10
    changed = owner.patch(f"/v1/billing/payables/{bill['id']}", json={"discount_pct": 3, "discount_days": 15}).json()["invoice"]
    assert changed["discount_pct"] == 3 and changed["discount_days"] == 15
    assert owner.patch(f"/v1/billing/payables/{bill['id']}", json={"discount_pct": 70, "discount_days": 5}).status_code == 400
    cleared = owner.patch(f"/v1/billing/payables/{bill['id']}", json={"discount_pct": 0}).json()["invoice"]
    assert cleared["discount_pct"] == 0 and cleared["discount_days"] == 0


def test_technicians_cannot_reach_the_bank() -> None:
    tech = _client(TECH)
    assert tech.get("/v1/billing/bank").status_code == 403
    assert tech.post("/v1/billing/bank/import", json={"text": f"{DAY}, x, 1.00"}).status_code == 403
