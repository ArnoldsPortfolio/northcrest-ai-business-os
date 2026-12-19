"""The main tools chained the way the staging smoke test walks them: import contacts, form to lead, invoice with a pay link, export."""

import io
import json
import os
import uuid
import zipfile

import psycopg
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
MAP = json.dumps({"name": "full_name", "phone": "phone", "email": "email"})


def _owner() -> TestClient:
    client = TestClient(app)
    assert client.post("/v1/session/login", json={"email": OWNER, "password": StaffLogin().password_for(OWNER)}).status_code == 200
    return client


def _clean() -> None:
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM leads WHERE source = 'core-slice web' OR contact_id IN (SELECT id FROM contacts WHERE email LIKE 'core.%@example.test')")
        conn.execute("DELETE FROM invoices WHERE title = 'Core slice job'")
        conn.execute("DELETE FROM contacts WHERE email LIKE 'core.%@example.test'")


def test_import_then_form_then_invoice_then_export(monkeypatch) -> None:
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://api.test")
    _clean()
    run = uuid.uuid4().hex[:8]  # a new file each run, so "same file again" is only the second upload within the run
    csv = f"name,phone,email\nCore Slice One,7025550301,core.one.{run}@example.test\nCore Slice Two,7025550302,core.two.{run}@example.test\n"
    try:
        owner = _owner()
        # C. Import contacts: preview, commit, the same file again is a repeat.
        dry = owner.post(
            "/v1/imports/dry-run", files={"file": ("contacts.csv", io.BytesIO(csv.encode()), "text/csv")}, data={"target": "leads", "mapping": MAP}
        )
        assert dry.status_code == 200, dry.text
        done = owner.post("/v1/imports/commit", json={"batch_id": dry.json()["batch_id"]})
        assert done.status_code == 200 and done.json()["imported"] == 2, done.text
        again = owner.post(
            "/v1/imports/dry-run", files={"file": ("contacts.csv", io.BytesIO(csv.encode()), "text/csv")}, data={"target": "leads", "mapping": MAP}
        )
        assert owner.post("/v1/imports/commit", json={"batch_id": again.json()["batch_id"]}).json()["replayed"] is True
        # E. A public form becomes a lead.
        form = owner.post("/v1/forms", json={"name": "Core slice", "source": "core-slice web", "offer_updates": False}).json()
        sent = TestClient(app).post(f"/v1/f/{form['token']}", data={"name": "Core Slice Form", "email": "core.form@example.test", "message": "Fence repair"})
        assert sent.status_code == 200, sent.text
        leads = owner.get("/v1/leads").json()
        rows = next((v for v in leads.values() if isinstance(v, list)), []) if isinstance(leads, dict) else leads
        assert any("core-slice web" in json.dumps(item) for item in rows), leads
        # F. An invoice with a pay link that loads with the company and the amount.
        people = owner.get("/v1/billing/sources").json()["contacts"]
        who = next(c for c in people if (c.get("email") or "").startswith("core.one"))
        made = owner.post("/v1/billing/receivables", json={"contact_id": who["id"], "title": "Core slice job", "amount": 250, "net_days": 14})
        assert made.status_code == 200, made.text
        sent_invoice = owner.post(f"/v1/billing/receivables/{made.json()['invoice']['id']}/send", json={"online_payment": True}).json()["invoice"]
        link = sent_invoice["pay_link"]
        page = TestClient(app).get(link.replace("https://api.test", ""), follow_redirects=False)
        assert page.status_code == 200 and "$250.00" in page.text and "Summit Peak" in page.text
        # H. The export holds the imported people and no secrets.
        archive = zipfile.ZipFile(io.BytesIO(owner.get("/v1/insights/export").content))
        contacts = archive.read("contacts.csv").decode()
        assert f"core.one.{run}@example.test" in contacts and "password" not in contacts.lower().splitlines()[0]
    finally:
        _clean()
