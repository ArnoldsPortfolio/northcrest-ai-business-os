"""Read and write one company's plan tier and feature-flag overrides."""

import json

import psycopg
from northcrest_core.entitlements import DEFAULT_TIER, FEATURE_KEYS, Entitlements, PlanCatalog
from psycopg.rows import dict_row


class EntitlementRejected(ValueError):
    """The plan tier or a feature override is not valid."""


class TenantEntitlementStore:
    """App-role reads for the signed-in company."""

    def __init__(self, conn) -> None:
        self._conn = conn

    def current(self) -> Entitlements:
        row = self._conn.execute(
            """
            SELECT plan_tier, feature_overrides
            FROM tenant_entitlements WHERE tenant_id = app_tenant()
            """
        ).fetchone()
        quotas = self._quotas()
        if row is None:
            return Entitlements(DEFAULT_TIER, {}, quotas)
        data = dict(row) if isinstance(row, dict) else {"plan_tier": row[0], "feature_overrides": row[1]}
        return Entitlements(str(data.get("plan_tier") or DEFAULT_TIER), _overrides(data.get("feature_overrides")), quotas)

    def _quotas(self) -> dict:
        row = self._conn.execute(
            """
            SELECT daily_token_limit, monthly_token_limit, monthly_email_limit, monthly_sms_limit, monthly_voice_minute_limit
            FROM tenant_quotas WHERE tenant_id = app_tenant()
            """
        ).fetchone()
        if row is None:
            return {}
        return (
            dict(row)
            if isinstance(row, dict)
            else {
                "daily_token_limit": row[0],
                "monthly_token_limit": row[1],
                "monthly_email_limit": row[2],
                "monthly_sms_limit": row[3],
                "monthly_voice_minute_limit": row[4],
            }
        )


class PlatformEntitlementStore:
    """Platform role writes any company's plan, flags, and Stripe ids."""

    def __init__(self, platform_dsn: str) -> None:
        self._dsn = platform_dsn

    def for_tenant(self, tenant_id: str) -> dict:
        with psycopg.connect(self._dsn, row_factory=dict_row) as conn:
            row = conn.execute(
                """
                SELECT plan_tier, feature_overrides, stripe_customer_id, stripe_subscription_id
                FROM tenant_entitlements WHERE tenant_id = %s::uuid
                """,
                (tenant_id,),
            ).fetchone()
        if row is None:
            return {"plan_tier": DEFAULT_TIER, "feature_overrides": {}, "stripe_customer_id": None, "stripe_subscription_id": None}
        return {
            "plan_tier": row["plan_tier"],
            "feature_overrides": _overrides(row["feature_overrides"]),
            "stripe_customer_id": row["stripe_customer_id"],
            "stripe_subscription_id": row["stripe_subscription_id"],
        }

    def tenant_for_customer(self, customer_id: str) -> str | None:
        if not customer_id:
            return None
        with psycopg.connect(self._dsn, row_factory=dict_row) as conn:
            row = conn.execute(
                "SELECT tenant_id FROM tenant_entitlements WHERE stripe_customer_id = %s",
                (customer_id,),
            ).fetchone()
        return None if row is None else str(row["tenant_id"])

    def save_plan(self, tenant_id: str, plan_tier: str | None = None, feature_overrides: dict | None = None) -> dict:
        current = self.for_tenant(tenant_id)
        tier = current["plan_tier"] if plan_tier is None else _tier(plan_tier)
        flags = current["feature_overrides"] if feature_overrides is None else _flag_overrides(feature_overrides)
        self._upsert(tenant_id, tier, flags, current["stripe_customer_id"], current["stripe_subscription_id"])
        return self.for_tenant(tenant_id)

    def apply_subscription(self, tenant_id: str, plan_tier: str, customer_id: str | None, subscription_id: str | None) -> dict:
        current = self.for_tenant(tenant_id)
        self._upsert(tenant_id, _tier(plan_tier), current["feature_overrides"], customer_id, subscription_id)
        return self.for_tenant(tenant_id)

    def _upsert(self, tenant_id: str, plan_tier: str, flags: dict, customer_id: str | None, subscription_id: str | None) -> None:
        with psycopg.connect(self._dsn) as conn:
            found = conn.execute("SELECT 1 FROM tenants WHERE id = %s::uuid AND deleted_at IS NULL", (tenant_id,)).fetchone()
            if found is None:
                raise LookupError("Not found")
            conn.execute(
                """
                INSERT INTO tenant_entitlements (
                  tenant_id, plan_tier, feature_overrides, stripe_customer_id, stripe_subscription_id, updated_at
                ) VALUES (%s::uuid, %s, %s::jsonb, %s, %s, now())
                ON CONFLICT (tenant_id) DO UPDATE SET
                  plan_tier = EXCLUDED.plan_tier,
                  feature_overrides = EXCLUDED.feature_overrides,
                  stripe_customer_id = COALESCE(EXCLUDED.stripe_customer_id, tenant_entitlements.stripe_customer_id),
                  stripe_subscription_id = EXCLUDED.stripe_subscription_id,
                  updated_at = now()
                """,
                (tenant_id, plan_tier, json.dumps(flags), customer_id or None, subscription_id or None),
            )
            conn.commit()


def _overrides(raw) -> dict:
    if raw is None:
        return {}
    if isinstance(raw, str):
        raw = json.loads(raw)
    if not isinstance(raw, dict):
        return {}
    return {key: bool(value) for key, value in raw.items() if key in FEATURE_KEYS and isinstance(value, bool)}


def _tier(value: str) -> str:
    if not PlanCatalog().known(value):
        raise EntitlementRejected("Plan must be pilot, tier_1, tier_2, or tier_3.")
    return value


def _flag_overrides(raw: dict) -> dict:
    if not isinstance(raw, dict):
        raise EntitlementRejected("Feature overrides must be an object of true, false, or null.")
    cleaned: dict[str, bool] = {}
    for key, value in raw.items():
        if key not in FEATURE_KEYS:
            raise EntitlementRejected("Unknown feature flag.")
        if value is None:
            continue
        if not isinstance(value, bool):
            raise EntitlementRejected("Each feature override must be true, false, or empty for the plan default.")
        cleaned[key] = value
    return cleaned
