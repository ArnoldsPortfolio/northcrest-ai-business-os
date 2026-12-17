"""The import wizard: detect, check, save, undo. Files are fictional."""

import io
import json
import os

import psycopg
import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api.main import app  # noqa: E402
from northcrest_imports.fields import guess_target, stage_word, suggest  # noqa: E402
from northcrest_imports.parse import FileParser  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
OWNER = "jordan.hale@summitpeak.example"
TECH = "riley.brooks@summitpeak.example"


def _login(email: str) -> TestClient:
    client = TestClient(app)
    assert client.post("/v1/session/login", json={"email": email, "password": "summit-peak-demo"}).status_code == 200
    return client


@pytest.fixture()
def owner() -> TestClient:
    return _login(OWNER)


@pytest.fixture(autouse=True)
def _clean():
    yield
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM quotes WHERE lead_id IN (SELECT id FROM leads WHERE source = 'wizardtest')")
        conn.execute("DELETE FROM leads WHERE source = 'wizardtest' OR external_id LIKE 'wiz-%'")
        conn.execute("DELETE FROM contacts WHERE external_id LIKE 'wiz-%' OR full_name LIKE 'Wizard test%'")
        conn.execute("DELETE FROM import_rows WHERE batch_id IN (SELECT id FROM import_batches WHERE byte_size < 5000)")
        conn.execute("DELETE FROM import_batches WHERE byte_size < 5000")


def _csv(text: str, name: str = "people.csv") -> dict:
    return {"file": (name, text.encode(), "text/csv")}


_CRM = (
    "First Name,Last Name,Cell #,E-mail,Lead Status,Zip Code,Notes,Customer ID\n"
    "Wizard test Ana,Ortiz,(303) 555-0151,ana.wiz@example.test,Open,80202,AC tune-up,wiz-1\n"
    "Wizard test Bo,Lin,3035550152,bo.wiz@example.test,Closed Won,80203,New furnace,wiz-2\n"
    "Wizard test Cy,Ray,,,Open,80204,No contact info,wiz-3\n"
)


def _workbook() -> bytes:
    book = Workbook()
    first = book.active
    first.title = "Customers"
    first.append(["Customer Name", "Phone Number", "Email Address", "Source"])
    first.append(["Wizard test Dee", "3035550153", "dee.wiz@example.test", "wizardtest"])
    second = book.create_sheet("Visits")
    second.append(["Tech", "Start Time", "End Time", "Name"])
    second.append(["Riley Brooks", "2031-01-05T09:00:00", "2031-01-05T10:00:00", "Wizard test Dee"])
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


# pure ---------------------------------------------------------------------------------------------


def test_common_crm_column_names_are_understood() -> None:
    mapping = suggest(["Cell #", "Customer Name", "E-mail", "Zip Code", "Deal Value", "Lead Source"], "leads")
    assert mapping == {
        "Cell #": "phone",
        "Customer Name": "full_name",
        "E-mail": "email",
        "Zip Code": "postal_code",
        "Deal Value": "quote_total",
        "Lead Source": "source",
    }
    assert guess_target(["Tech", "Start Time", "End Time"]) == "appointments"
    assert guess_target(["Name", "Phone"]) == "leads"
    assert stage_word("Closed Won") == "won" and stage_word("Proposal Sent") == "quoted" and stage_word("Weird") == "Weird"


def test_first_and_last_name_are_joined_and_tabs_are_read() -> None:
    headers, rows = FileParser().parse("x.csv", b"First Name\tLast Name\tPhone\nAna\tOrtiz\t3035550151\n")
    assert "Full name" in headers and rows[0]["Full name"] == "Ana Ortiz" and rows[0]["Phone"] == "3035550151"


def test_every_sheet_of_a_workbook_is_listed() -> None:
    sheets = FileParser().sheets("book.xlsx", _workbook())
    assert [(s["name"], s["row_count"]) for s in sheets] == [("Customers", 1), ("Visits", 1)]


# api ----------------------------------------------------------------------------------------------


def test_detect_guesses_the_kind_and_columns_for_each_sheet(owner: TestClient) -> None:
    found = owner.post("/v1/imports/detect", files={"file": ("book.xlsx", _workbook(), "application/octet-stream")}).json()
    kinds = {sheet["name"]: sheet["target"] for sheet in found["sheets"]}
    assert kinds == {"Customers": "leads", "Visits": "appointments"}
    assert found["sheets"][0]["mapping"]["Customer Name"] == "full_name"
    crm = owner.post("/v1/imports/detect", files=_csv(_CRM)).json()["sheets"][0]
    assert crm["mapping"]["Full name"] == "full_name" and crm["mapping"]["Lead Status"] == "stage" and "Customer ID" not in crm["unmapped"]


def test_check_save_and_undo_an_import(owner: TestClient) -> None:
    check = owner.post("/v1/imports/dry-run", files=_csv(_CRM), data={"target": "leads", "mapping": "{}", "sheet": "0"})
    assert check.status_code == 200, check.text
    body = check.json()
    assert body["summary"]["ready"] == 2 and body["summary"]["needs_fix"] == 1 and body["summary"]["new_people"] == 2
    assert body["problems"] == [{"row": 4, "message": "This row needs a phone number or an email."}]
    saved = owner.post("/v1/imports/commit", json={"batch_id": body["batch_id"]}).json()
    assert saved["imported"] == 2
    with psycopg.connect(MIGRATE) as conn:
        stages = dict(conn.execute("SELECT external_id, stage FROM leads WHERE external_id LIKE 'wiz-%'").fetchall())
    assert stages == {"wiz-1": "new", "wiz-2": "won"}
    history = owner.get("/v1/imports/history").json()
    top = history["items"][0]
    assert top["id"] == body["batch_id"] and top["leads"] == 2 and top["can_undo"] is True
    undone = owner.post("/v1/imports/undo", json={"batch_id": body["batch_id"]})
    assert undone.status_code == 200 and undone.json()["leads"] == 2 and undone.json()["people"] == 2
    with psycopg.connect(MIGRATE) as conn:
        left = conn.execute("SELECT count(*) FROM leads WHERE external_id LIKE 'wiz-%' AND deleted_at IS NULL").fetchone()[0]
        people = conn.execute("SELECT count(*) FROM contacts WHERE full_name LIKE 'Wizard test%' AND deleted_at IS NULL").fetchone()[0]
    assert (left, people) == (0, 0)
    assert owner.post("/v1/imports/undo", json={"batch_id": body["batch_id"]}).status_code == 400
    assert owner.post("/v1/imports/commit", json={"batch_id": body["batch_id"]}).status_code == 400
    again = owner.post("/v1/imports/dry-run", files=_csv(_CRM), data={"target": "leads", "mapping": "{}", "sheet": "0"}).json()
    assert owner.post("/v1/imports/commit", json={"batch_id": again["batch_id"]}).json()["imported"] == 2


def test_a_person_already_in_the_app_is_matched_not_duplicated(owner: TestClient) -> None:
    first = owner.post("/v1/imports/dry-run", files=_csv(_CRM), data={"target": "leads", "mapping": "{}"}).json()
    owner.post("/v1/imports/commit", json={"batch_id": first["batch_id"]})
    more = _CRM.replace("wiz-1", "wiz-9").replace("wiz-2", "wiz-8")
    second = owner.post("/v1/imports/dry-run", files=_csv(more, "more.csv"), data={"target": "leads", "mapping": "{}"}).json()
    assert second["summary"]["existing_people"] == 2 and second["summary"]["new_people"] == 0
    owner.post("/v1/imports/commit", json={"batch_id": second["batch_id"]})
    owner.post("/v1/imports/undo", json={"batch_id": second["batch_id"]})
    with psycopg.connect(MIGRATE) as conn:
        people = conn.execute("SELECT count(*) FROM contacts WHERE full_name LIKE 'Wizard test%' AND deleted_at IS NULL").fetchone()[0]
    assert people == 2


def test_a_second_sheet_of_the_same_file_is_its_own_import(owner: TestClient) -> None:
    book = {"file": ("book.xlsx", _workbook(), "application/octet-stream")}
    leads = owner.post("/v1/imports/dry-run", files=book, data={"target": "leads", "mapping": "{}", "sheet": "0"}).json()
    book = {"file": ("book.xlsx", _workbook(), "application/octet-stream")}
    mapping = json.dumps({"Tech": "technician_name", "Start Time": "starts_at", "End Time": "ends_at"})
    visits = owner.post("/v1/imports/dry-run", files=book, data={"target": "appointments", "mapping": mapping, "sheet": "1"}).json()
    assert leads["summary"]["ready"] == 1 and visits["summary"]["ready"] == 1
    assert owner.post("/v1/imports/commit", json={"batch_id": leads["batch_id"]}).json()["imported"] == 1
    assert owner.post("/v1/imports/commit", json={"batch_id": visits["batch_id"]}).json()["imported"] == 1
    undone = owner.post("/v1/imports/undo", json={"batch_id": visits["batch_id"]}).json()
    assert undone["visits"] == 1
    assert owner.post("/v1/imports/undo", json={"batch_id": leads["batch_id"]}).json()["leads"] == 1


def test_old_imports_cannot_be_undone_and_technicians_cannot_import(owner: TestClient) -> None:
    check = owner.post("/v1/imports/dry-run", files=_csv(_CRM), data={"target": "leads", "mapping": "{}"}).json()
    owner.post("/v1/imports/commit", json={"batch_id": check["batch_id"]})
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("UPDATE import_batches SET updated_at = now() - interval '8 days' WHERE id = %s", (check["batch_id"],))
    refused = owner.post("/v1/imports/undo", json={"batch_id": check["batch_id"]})
    assert refused.status_code == 400 and "7 days" in refused.json()["detail"]
    assert owner.get("/v1/imports/history").json()["items"][0]["can_undo"] is False
    tech = _login(TECH)
    assert tech.post("/v1/imports/detect", files=_csv(_CRM)).status_code == 403
    assert tech.get("/v1/imports/history").status_code == 403
    assert tech.post("/v1/imports/undo", json={"batch_id": check["batch_id"]}).status_code == 403


def test_a_wrong_file_type_gets_a_helpful_message(owner: TestClient) -> None:
    response = owner.post("/v1/imports/detect", files={"file": ("notes.pdf", b"x", "application/pdf")})
    assert response.status_code == 400 and "Save as or Download" in response.json()["detail"]
