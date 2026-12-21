"""Postgres adapter for texting-number onboarding. One query per method. RLS hides other tenants."""

import psycopg
from psycopg import Connection
from psycopg.rows import dict_row


def resolve_sms_policy(conn: Connection, slug: str) -> dict | None:
    return conn.execute("SELECT * FROM app_resolve_sms_policy(%s)", (slug,)).fetchone()


class SmsOnboardingStore:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def current(self) -> dict | None:
        return self._one(
            """
            SELECT number_type, preferred_area_code, provisioned_phone_number, signalwire_number_sid,
                   legal_business_name, ein_last4, ein_sealed, business_address, website_url, contact_name,
                   contact_email, contact_phone, opt_in_slug, registration_status, provider_brand_id,
                   provider_campaign_id, rejection_reason, webhook_sms_url, webhook_voice_url, webhook_status_url,
                   submitted_at, reviewed_at, created_at, updated_at
            FROM tenant_sms_onboarding
            WHERE deleted_at IS NULL
            """
        )

    def ensure(self) -> None:
        self._conn.execute("INSERT INTO tenant_sms_onboarding (tenant_id) VALUES (app_tenant()) ON CONFLICT (tenant_id) DO NOTHING")

    def save_profile(self, fields: dict) -> None:
        self.ensure()
        self._conn.execute(
            """
            UPDATE tenant_sms_onboarding SET
              number_type = %(number_type)s,
              preferred_area_code = %(preferred_area_code)s,
              legal_business_name = %(legal_business_name)s,
              ein_last4 = %(ein_last4)s,
              ein_sealed = %(ein_sealed)s,
              business_address = %(business_address)s,
              website_url = %(website_url)s,
              contact_name = %(contact_name)s,
              contact_email = %(contact_email)s,
              contact_phone = %(contact_phone)s,
              opt_in_slug = COALESCE(opt_in_slug, %(opt_in_slug)s),
              registration_status = CASE
                WHEN registration_status IN ('submitted', 'in_review', 'approved') THEN registration_status
                ELSE 'draft'
              END
            WHERE deleted_at IS NULL
            """,
            fields,
        )

    def save_number(self, fields: dict) -> None:
        self._conn.execute(
            """
            UPDATE tenant_sms_onboarding SET
              provisioned_phone_number = %(provisioned_phone_number)s,
              signalwire_number_sid = %(signalwire_number_sid)s,
              webhook_sms_url = %(webhook_sms_url)s,
              webhook_voice_url = %(webhook_voice_url)s,
              webhook_status_url = %(webhook_status_url)s,
              registration_status = CASE
                WHEN registration_status IN ('submitted', 'in_review', 'approved') THEN registration_status
                ELSE 'number_provisioned'
              END
            WHERE deleted_at IS NULL
            """,
            fields,
        )

    def save_texting_number(self, from_number: str) -> None:
        self._conn.execute("INSERT INTO texting_settings (tenant_id) VALUES (app_tenant()) ON CONFLICT (tenant_id) DO NOTHING")
        self._conn.execute(
            "UPDATE texting_settings SET from_number = %s, updated_at = now()",
            (from_number,),
        )

    def mark_submitted(self, fields: dict) -> None:
        self._conn.execute(
            """
            UPDATE tenant_sms_onboarding SET
              provider_brand_id = %(provider_brand_id)s,
              provider_campaign_id = %(provider_campaign_id)s,
              registration_status = %(registration_status)s,
              rejection_reason = %(rejection_reason)s,
              submitted_at = COALESCE(submitted_at, now())
            WHERE deleted_at IS NULL
            """,
            fields,
        )

    def mark_status(self, fields: dict) -> None:
        self._conn.execute(
            """
            UPDATE tenant_sms_onboarding SET
              registration_status = %(registration_status)s,
              rejection_reason = %(rejection_reason)s,
              reviewed_at = CASE
                WHEN %(registration_status)s IN ('approved', 'rejected') THEN now()
                ELSE reviewed_at
              END
            WHERE deleted_at IS NULL
            """,
            fields,
        )

    def slug_taken(self, slug: str) -> bool:
        row = self._conn.execute("SELECT app_sms_slug_taken(%s) AS taken", (slug,)).fetchone()
        return bool(row and row["taken"])

    def _one(self, sql: str, params: dict | None = None) -> dict | None:
        row = self._conn.execute(sql, params or {}).fetchone()
        return dict(row) if row else None


class PlatformSmsOnboardingStore:
    """Platform role reads and overrides every company's registration. EIN ciphertext is never selected."""

    def __init__(self, platform_dsn: str) -> None:
        self._dsn = platform_dsn

    def listing(self) -> list[dict]:
        with psycopg.connect(self._dsn, row_factory=dict_row) as conn:
            rows = conn.execute(
                """
                SELECT o.tenant_id, t.name AS company_name, o.number_type, o.provisioned_phone_number,
                       o.legal_business_name, o.ein_last4, o.registration_status, o.rejection_reason,
                       o.opt_in_slug, o.submitted_at, o.updated_at
                FROM tenant_sms_onboarding o
                JOIN tenants t ON t.id = o.tenant_id
                WHERE o.deleted_at IS NULL
                ORDER BY o.updated_at DESC
                LIMIT 200
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def override(self, tenant_id: str, status: str, reason: str) -> dict | None:
        with psycopg.connect(self._dsn, row_factory=dict_row) as conn:
            row = conn.execute(
                """
                UPDATE tenant_sms_onboarding SET
                  registration_status = %s,
                  rejection_reason = %s,
                  reviewed_at = CASE WHEN %s IN ('approved', 'rejected') THEN now() ELSE reviewed_at END
                WHERE tenant_id = %s AND deleted_at IS NULL
                RETURNING tenant_id, registration_status, rejection_reason, reviewed_at
                """,
                (status, reason, status, tenant_id),
            ).fetchone()
            conn.commit()
        return dict(row) if row else None
