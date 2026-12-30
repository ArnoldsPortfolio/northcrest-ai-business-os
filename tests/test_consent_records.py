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


def test_a_stop_after_a_grant_ends_consent_and_a_later_grant_restores_it() -> None:
    tenant_id = _tenant_id()
    with tenant_connection(os.environ["DATABASE_URL"], tenant_id) as conn:
        for granted, when in ((True, "2026-01-01"), (False, "2026-02-01")):
            conn.execute(
                "INSERT INTO consent_records (tenant_id, phone, channel, granted, created_at) VALUES (app_tenant(), '7025550166', 'sms', %s, %s)",
                (granted, when),
            )
        records = ConsentRepository(conn)
        try:
            assert records.granted("sms", "7025550166") is False and records.latest("sms", "7025550166") is False
            conn.execute(
                "INSERT INTO consent_records (tenant_id, phone, channel, granted, created_at) VALUES (app_tenant(), '7025550166', 'sms', true, '2026-03-01')"
            )
            assert records.granted("sms", "7025550166") is True
        finally:
            conn.execute("DELETE FROM consent_records WHERE phone = '7025550166'")


def test_a_number_saved_with_the_country_code_matches_the_same_number_without_it() -> None:
    """The intake flow stores +1 and ten digits; the seed and callers use ten digits. Both are one number."""
    with tenant_connection(os.environ["DATABASE_URL"], _tenant_id()) as conn:
        conn.execute("INSERT INTO consent_records (tenant_id, phone, channel, granted) VALUES (app_tenant(), '+17025550155', 'sms', true)")
        try:
            assert ConsentRepository(conn).granted("sms", "(702) 555-0155") is True
            assert ConsentRepository(conn).granted("sms", "7025550156") is False
        finally:
            conn.execute("DELETE FROM consent_records WHERE phone = '+17025550155'")
