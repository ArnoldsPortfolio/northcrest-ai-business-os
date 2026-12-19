import io
import os
import zipfile

import psycopg
import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api.main import app  # noqa: E402
from northcrest_db.export_store import safe_cell  # noqa: E402

from staff_login import StaffLogin  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
OWNER = "jordan.hale@summitpeak.example"


def _login(client: TestClient, email: str) -> None:
    response = client.post("/v1/session/login", json={"email": email, "password": StaffLogin().password_for(email)})
    assert response.status_code == 200, response.text


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


def test_cells_that_start_like_formulas_are_quoted():
    assert safe_cell("=SUM(A1)") == "'=SUM(A1)"
    assert safe_cell("+1 555") == "'+1 555"
    assert safe_cell("@home") == "'@home"
    assert safe_cell("Jordan") == "Jordan"
    assert safe_cell(None) == ""
    assert safe_cell(["a", "b"]) == "a; b"


def test_owner_downloads_a_zip_with_only_their_company(client: TestClient):
    _login(client, OWNER)
    response = client.get("/v1/insights/export")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    assert "attachment" in response.headers["content-disposition"]
    archive = zipfile.ZipFile(io.BytesIO(response.content))
    names = archive.namelist()
    assert "contacts.csv" in names and "invoices.csv" in names and "README.txt" in names
    contacts = archive.read("contacts.csv").decode()
    header = contacts.splitlines()[0]
    assert "full_name" in header and "tenant_id" not in header
    # No credential-like column leaves the building.
    for name in names:
        first = archive.read(name).decode().splitlines()[0] if name.endswith(".csv") else ""
        assert "token" not in first and "password" not in first and "secret" not in first
    # The file holds exactly this company's live contacts.
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        own = conn.execute("SELECT tenant_id FROM users WHERE email = %s", (OWNER,)).fetchone()[0]
        mine = conn.execute("SELECT count(*) FROM contacts WHERE tenant_id = %s AND deleted_at IS NULL", (own,)).fetchone()[0]
    assert len(contacts.strip().splitlines()) - 1 == mine


def test_the_download_is_written_to_the_ledger(client: TestClient):
    _login(client, OWNER)
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        before = conn.execute("SELECT count(*) FROM action_log WHERE tool = 'export_data'").fetchone()[0]
    assert client.get("/v1/insights/export").status_code == 200
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        after = conn.execute("SELECT count(*) FROM action_log WHERE tool = 'export_data' AND state = 'completed'").fetchone()[0]
    assert after == before + 1


@pytest.mark.parametrize("email", ["casey.nguyen@summitpeak.example", "riley.brooks@summitpeak.example"])
def test_staff_cannot_download(client: TestClient, email: str):
    _login(client, email)
    assert client.get("/v1/insights/export").status_code == 403


def test_signed_out_is_refused(client: TestClient):
    assert client.get("/v1/insights/export").status_code == 401
