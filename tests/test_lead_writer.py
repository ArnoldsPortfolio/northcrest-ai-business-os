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


def test_create_lead_reuses_a_unique_existing_name() -> None:
    tenant = _tenant()
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM leads WHERE contact_id IN (SELECT id FROM contacts WHERE full_name = 'Lead Writer Sam')")
        conn.execute("DELETE FROM contacts WHERE full_name = 'Lead Writer Sam'")
        contact = conn.execute(
            "INSERT INTO contacts (tenant_id, full_name, email) VALUES (%s, 'Lead Writer Sam', 'sam.writer@example.test') RETURNING id",
            (tenant,),
        ).fetchone()[0]
    try:
        with tenant_connection(DSN, tenant) as conn:
            saved = PostgresLeadWriter(conn).create(
                {
                    "name": "Lead Writer Sam",
                    "email": "",
                    "phone": "",
                    "problem": "Fence repair",
                    "postal_code": "",
                    "budget": None,
                    "source": "assistant",
                }
            )
        assert saved["contact_id"] == str(contact)
        with psycopg.connect(MIGRATE) as conn:
            count = conn.execute("SELECT count(*) FROM contacts WHERE full_name = 'Lead Writer Sam' AND deleted_at IS NULL").fetchone()[0]
        assert count == 1
    finally:
        with psycopg.connect(MIGRATE, autocommit=True) as conn:
            conn.execute("DELETE FROM leads WHERE contact_id IN (SELECT id FROM contacts WHERE full_name = 'Lead Writer Sam')")
            conn.execute("DELETE FROM contacts WHERE full_name = 'Lead Writer Sam'")
