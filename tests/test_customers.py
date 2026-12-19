"""The Customers list: imported people, plus anyone the company has done business with."""

import os

import psycopg
import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api.main import app  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]


def _login(email: str) -> TestClient:
    client = TestClient(app)
    assert client.post("/v1/session/login", json={"email": email, "password": "summit-peak-demo"}).status_code == 200
    return client


@pytest.fixture(autouse=True)
def _clean():
    yield
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM invoice_events WHERE subject_id IN (SELECT id FROM invoices WHERE title LIKE 'Customer test%')")
        conn.execute("DELETE FROM invoices WHERE title LIKE 'Customer test%'")
        conn.execute("DELETE FROM leads WHERE contact_id IN (SELECT id FROM contacts WHERE full_name LIKE 'Import Customer%')")
        conn.execute("DELETE FROM contacts WHERE full_name LIKE 'Customer test%' OR full_name LIKE 'Import Customer%'")


def _contact(name: str) -> str:
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        tenant = conn.execute("SELECT id FROM tenants WHERE slug = 'summit-peak'").fetchone()[0]
        sql = "INSERT INTO contacts (tenant_id, full_name, email) VALUES (%s, %s, 'c@example.test') RETURNING id"
        return str(conn.execute(sql, (tenant, name)).fetchone()[0])


def test_imported_contacts_show_on_the_customers_list() -> None:
    owner = _login("jordan.hale@summitpeak.example")
    csv = "name,phone,email\nImport Customer One,7025550191,import.one@example.test\nImport Customer Two,7025550192,import.two@example.test\n"
    mapping = '{"name":"full_name","phone":"phone","email":"email"}'
    dry = owner.post(
        "/v1/imports/dry-run",
        files={"file": ("customers.csv", csv.encode(), "text/csv")},
        data={"target": "leads", "mapping": mapping},
    )
    assert dry.status_code == 200, dry.text
    committed = owner.post("/v1/imports/commit", json={"batch_id": dry.json()["batch_id"]})
    assert committed.status_code == 200, committed.text
    names = [c["full_name"] for c in owner.get("/v1/sales/customers").json()["customers"]]
    assert "Import Customer One" in names and "Import Customer Two" in names
    assert names.count("Import Customer One") == 1
    body = owner.get("/v1/sales/customers").json()
    assert body["totals"]["count"] == len(body["customers"])


def test_a_person_with_a_sent_invoice_is_a_customer_and_a_bare_contact_is_not() -> None:
    owner = _login("jordan.hale@summitpeak.example")
    buyer, stranger = _contact("Customer test Buyer"), _contact("Customer test Stranger")
    made = owner.post("/v1/billing/receivables", json={"contact_id": buyer, "title": "Customer test job", "amount": 400}).json()["invoice"]
    names = [c["full_name"] for c in owner.get("/v1/sales/customers").json()["customers"]]
    assert "Customer test Buyer" not in names  # a draft is not business yet
    owner.post(f"/v1/billing/receivables/{made['id']}/send", json={"online_payment": False})
    body = owner.get("/v1/sales/customers").json()
    row = next(c for c in body["customers"] if c["full_name"] == "Customer test Buyer")
    assert float(row["invoiced"]) == 400 and float(row["outstanding"]) == 400
    assert stranger not in [c["id"] for c in body["customers"]]
    owner.post(f"/v1/billing/receivables/{made['id']}/payments", json={"amount": 400, "kind": "final", "method": "bank"})
    paid = next(c for c in owner.get("/v1/sales/customers").json()["customers"] if c["full_name"] == "Customer test Buyer")
    assert float(paid["outstanding"]) == 0 and float(paid["invoiced"]) == 400


def test_only_the_office_sees_customers_and_only_its_own_company() -> None:
    assert _login("riley.brooks@summitpeak.example").get("/v1/sales/customers").status_code == 403
    owner = _login("jordan.hale@summitpeak.example")
    body = owner.get("/v1/sales/customers").json()
    assert body["totals"]["count"] == len(body["customers"])
    with psycopg.connect(MIGRATE) as conn:
        other = {str(r[0]) for r in conn.execute("SELECT c.id FROM contacts c JOIN tenants t ON t.id = c.tenant_id WHERE t.slug <> 'summit-peak'")}
    assert not other & {c["id"] for c in body["customers"]}
