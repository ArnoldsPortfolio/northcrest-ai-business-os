"""Platform admin reads and writes per-company pilot quota overrides."""

import psycopg
from northcrest_core.pilot import PilotLimits
from psycopg.rows import dict_row

_FIELDS = ("daily_token_limit", "monthly_token_limit", "monthly_email_limit", "monthly_sms_limit")


class QuotaRejected(ValueError):
    """The override is not a whole number of zero or more, or null to clear it."""


class TenantQuotaStore:
    def __init__(self, platform_dsn: str) -> None:
        self._dsn = platform_dsn

    def listing(self) -> list[dict]:
        with psycopg.connect(self._dsn, row_factory=dict_row) as conn:
            rows = conn.execute(
                """
                SELECT t.id, t.name, t.slug,
                       q.daily_token_limit, q.monthly_token_limit, q.monthly_email_limit, q.monthly_sms_limit
                FROM tenants t
                LEFT JOIN tenant_quotas q ON q.tenant_id = t.id
                WHERE t.deleted_at IS NULL
                ORDER BY t.name
                """
            ).fetchall()
        return [self._present(row) for row in rows]

    def save(self, tenant_id: str, fields: dict) -> dict:
        cleaned = {key: _override(fields.get(key)) for key in _FIELDS}
        with psycopg.connect(self._dsn, row_factory=dict_row) as conn:
            found = conn.execute("SELECT id, name, slug FROM tenants WHERE id = %s::uuid AND deleted_at IS NULL", (tenant_id,)).fetchone()
            if found is None:
                raise LookupError("Not found")
            conn.execute(
                """
                INSERT INTO tenant_quotas (tenant_id, daily_token_limit, monthly_token_limit, monthly_email_limit, monthly_sms_limit, updated_at)
                VALUES (%s::uuid, %s, %s, %s, %s, now())
                ON CONFLICT (tenant_id) DO UPDATE SET
                  daily_token_limit = EXCLUDED.daily_token_limit,
                  monthly_token_limit = EXCLUDED.monthly_token_limit,
                  monthly_email_limit = EXCLUDED.monthly_email_limit,
                  monthly_sms_limit = EXCLUDED.monthly_sms_limit,
                  updated_at = now()
                """,
                (tenant_id, cleaned["daily_token_limit"], cleaned["monthly_token_limit"], cleaned["monthly_email_limit"], cleaned["monthly_sms_limit"]),
            )
            conn.commit()
        return self._present({**found, **cleaned})

    def _present(self, row: dict) -> dict:
        overrides = {key: row.get(key) for key in _FIELDS}
        return {
            "tenant_id": str(row["id"]),
            "name": row["name"],
            "slug": row["slug"],
            "overrides": overrides,
            "effective": PilotLimits(overrides).snapshot(),
        }


def _override(value) -> int | None:
    if value is None or value == "":
        return None
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise QuotaRejected("Each limit must be a whole number, or empty to use the default.") from exc
    if number < 0:
        raise QuotaRejected("Each limit must be a whole number, or empty to use the default.")
    return number
