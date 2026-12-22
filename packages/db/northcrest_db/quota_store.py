"""Platform admin reads and writes per-company quota, plan, and feature overrides."""

import psycopg
from northcrest_core.entitlements import DEFAULT_TIER, Entitlements
from northcrest_core.pilot import PilotLimits
from psycopg.rows import dict_row

from northcrest_db.entitlement_store import EntitlementRejected, PlatformEntitlementStore, _overrides

_FIELDS = ("daily_token_limit", "monthly_token_limit", "monthly_email_limit", "monthly_sms_limit", "monthly_voice_minute_limit")


class QuotaRejected(ValueError):
    """The override is not a whole number of zero or more, or null to clear it."""


class TenantQuotaStore:
    def __init__(self, platform_dsn: str) -> None:
        self._dsn = platform_dsn
        self._plans = PlatformEntitlementStore(platform_dsn)

    def listing(self) -> list[dict]:
        with psycopg.connect(self._dsn, row_factory=dict_row) as conn:
            rows = conn.execute(
                """
                SELECT t.id, t.name, t.slug,
                       q.daily_token_limit, q.monthly_token_limit, q.monthly_email_limit, q.monthly_sms_limit, q.monthly_voice_minute_limit,
                       e.plan_tier, e.feature_overrides
                FROM tenants t
                LEFT JOIN tenant_quotas q ON q.tenant_id = t.id
                LEFT JOIN tenant_entitlements e ON e.tenant_id = t.id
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
                INSERT INTO tenant_quotas (
                  tenant_id, daily_token_limit, monthly_token_limit, monthly_email_limit, monthly_sms_limit, monthly_voice_minute_limit, updated_at
                )
                VALUES (%s::uuid, %s, %s, %s, %s, %s, now())
                ON CONFLICT (tenant_id) DO UPDATE SET
                  daily_token_limit = EXCLUDED.daily_token_limit,
                  monthly_token_limit = EXCLUDED.monthly_token_limit,
                  monthly_email_limit = EXCLUDED.monthly_email_limit,
                  monthly_sms_limit = EXCLUDED.monthly_sms_limit,
                  monthly_voice_minute_limit = EXCLUDED.monthly_voice_minute_limit,
                  updated_at = now()
                """,
                (
                    tenant_id,
                    cleaned["daily_token_limit"],
                    cleaned["monthly_token_limit"],
                    cleaned["monthly_email_limit"],
                    cleaned["monthly_sms_limit"],
                    cleaned["monthly_voice_minute_limit"],
                ),
            )
            conn.commit()
        try:
            plan = self._plans.save_plan(tenant_id, fields.get("plan_tier"), fields.get("feature_overrides"))
        except EntitlementRejected as exc:
            raise QuotaRejected(str(exc)) from exc
        return self._present({**found, **cleaned, **plan})

    def _present(self, row: dict) -> dict:
        overrides = {key: row.get(key) for key in _FIELDS}
        plan_tier = str(row.get("plan_tier") or DEFAULT_TIER)
        flags = _overrides(row.get("feature_overrides"))
        resolved = Entitlements(plan_tier, flags, overrides)
        return {
            "tenant_id": str(row["id"]),
            "name": row["name"],
            "slug": row["slug"],
            "plan_tier": plan_tier,
            "feature_overrides": flags,
            "features": resolved.features(),
            "overrides": overrides,
            "effective": PilotLimits(overrides, plan_tier).snapshot(),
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
