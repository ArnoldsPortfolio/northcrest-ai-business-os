"""consent_records is the grant. An SMS row does not allow email or a call."""

import os

import psycopg
import pytest
from northcrest_db.consent_records import ConsentRepository
from northcrest_db.session import tenant_connection
from psycopg.rows import dict_row

os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")


def _tenant_id() -> str:
    with psycopg.connect(os.environ["DATABASE_URL_MIGRATE"], row_factory=dict_row) as conn:
        row = conn.execute("SELECT id FROM tenants WHERE slug = 'summit-peak'").fetchone()
    if row is None:
        pytest.skip("summit-peak is not seeded")
    return str(row["id"])


def test_seed_sms_grant_does_not_cover_email_or_voice() -> None:
    tenant_id = _tenant_id()
    with tenant_connection(os.environ["DATABASE_URL"], tenant_id) as conn:
        records = ConsentRepository(conn)
        assert records.granted("sms", "7025550101") is True
        assert records.granted("sms", "(702) 555-0101") is True
        assert records.granted("email", "7025550101") is False
        assert records.granted("voice", "7025550101") is False
        assert records.granted("sms", "7025550177") is False


def test_email_grant_is_the_address_on_that_channel_only() -> None:
    tenant_id = _tenant_id()
    with tenant_connection(os.environ["DATABASE_URL"], tenant_id) as conn:
        conn.execute(
            """
            INSERT INTO consent_records (tenant_id, phone, channel, granted)
            VALUES (app_tenant(), 'casey@example.com', 'email', true)
            """
        )
        records = ConsentRepository(conn)
        try:
            assert records.granted("email", "Casey@Example.com") is True
            assert records.granted("sms", "casey@example.com") is False
            assert records.granted("voice", "casey@example.com") is False
        finally:
            conn.execute("DELETE FROM consent_records WHERE phone = 'casey@example.com' AND channel = 'email'")
