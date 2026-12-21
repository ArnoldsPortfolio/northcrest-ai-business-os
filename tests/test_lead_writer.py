"""Chat lead writer reuses an existing contact instead of copying the person."""

import os

import psycopg
from northcrest_adapters.lead_writer import PostgresLeadWriter
from northcrest_db.session import tenant_connection

os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
DSN = os.environ["DATABASE_URL"]


def _tenant() -> str:
    with psycopg.connect(MIGRATE) as conn:
        return str(conn.execute("SELECT id FROM tenants WHERE slug = 'summit-peak'").fetchone()[0])


def _lead_fields(name: str) -> dict:
    return {
        "name": name,
        "email": "",
        "phone": "",
        "problem": "Fence repair",
        "postal_code": "",
        "budget": None,
        "source": "assistant",
    }


def _wipe(name: str) -> None:
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM leads WHERE contact_id IN (SELECT id FROM contacts WHERE full_name = %s)", (name,))
        conn.execute("DELETE FROM contacts WHERE full_name = %s", (name,))


def test_create_lead_saves_name_email_and_phone() -> None:
    tenant = _tenant()
    name = "Lead Writer Chen"
    _wipe(name)
    fields = {
        **_lead_fields(name),
        "email": "riley.chen@example.test",
        "phone": "702-555-0144",
    }
    try:
        with tenant_connection(DSN, tenant) as conn:
            saved = PostgresLeadWriter(conn).create(fields)
        with psycopg.connect(MIGRATE) as conn:
            row = conn.execute(
                "SELECT full_name, email, phone FROM contacts WHERE id = %s",
                (saved["contact_id"],),
            ).fetchone()
        assert row == (name, "riley.chen@example.test", "702-555-0144")
    finally:
        _wipe(name)


def test_create_lead_fills_blank_email_and_phone_on_a_reused_contact() -> None:
    tenant = _tenant()
    name = "Lead Writer Blank"
    _wipe(name)
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        contact = conn.execute(
            "INSERT INTO contacts (tenant_id, full_name) VALUES (%s, %s) RETURNING id",
            (tenant, name),
        ).fetchone()[0]
    fields = {
        **_lead_fields(name),
        "email": "blank.writer@example.test",
        "phone": "702-555-0166",
    }
    try:
        with tenant_connection(DSN, tenant) as conn:
            saved = PostgresLeadWriter(conn).create(fields)
        assert saved["contact_id"] == str(contact)
        with psycopg.connect(MIGRATE) as conn:
            row = conn.execute("SELECT email, phone FROM contacts WHERE id = %s", (contact,)).fetchone()
        assert row == ("blank.writer@example.test", "702-555-0166")
    finally:
        _wipe(name)


def test_create_lead_reuses_a_unique_existing_name() -> None:
    tenant = _tenant()
    name = "Lead Writer Sam"
    _wipe(name)
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        contact = conn.execute(
            "INSERT INTO contacts (tenant_id, full_name, email) VALUES (%s, %s, 'sam.writer@example.test') RETURNING id",
            (tenant, name),
        ).fetchone()[0]
    try:
        with tenant_connection(DSN, tenant) as conn:
            saved = PostgresLeadWriter(conn).create(_lead_fields(name))
        assert saved["contact_id"] == str(contact)
        with psycopg.connect(MIGRATE) as conn:
            count = conn.execute("SELECT count(*) FROM contacts WHERE full_name = %s AND deleted_at IS NULL", (name,)).fetchone()[0]
        assert count == 1
    finally:
        _wipe(name)


def test_create_lead_reuses_the_named_contact_that_has_details() -> None:
    tenant = _tenant()
    name = "Lead Writer Rivera"
    _wipe(name)
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        blank = conn.execute(
            "INSERT INTO contacts (tenant_id, full_name) VALUES (%s, %s) RETURNING id",
            (tenant, name),
        ).fetchone()[0]
        detailed = conn.execute(
            """
            INSERT INTO contacts (tenant_id, full_name, email, phone)
            VALUES (%s, %s, 'rivera.writer@example.test', '555-010-0199')
            RETURNING id
            """,
            (tenant, name),
        ).fetchone()[0]
    try:
        with tenant_connection(DSN, tenant) as conn:
            saved = PostgresLeadWriter(conn).create(_lead_fields(name))
        assert saved["contact_id"] == str(detailed)
        assert saved["contact_id"] != str(blank)
        with psycopg.connect(MIGRATE) as conn:
            count = conn.execute("SELECT count(*) FROM contacts WHERE full_name = %s AND deleted_at IS NULL", (name,)).fetchone()[0]
        assert count == 2
    finally:
        _wipe(name)
