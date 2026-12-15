"""client_onboarding rows. tenant_id is app_tenant() on every statement."""

from psycopg import Connection

_COLUMNS = "status, business_name, city, trade, offer_id, workflow_id::text AS workflow_id"

_READ = f"SELECT {_COLUMNS} FROM client_onboarding WHERE tenant_id = app_tenant()"

_NAME = "SELECT name FROM tenants WHERE id = app_tenant() AND deleted_at IS NULL"

_COMPANY = """
SELECT vertical, config, go_live,
       EXISTS (SELECT 1 FROM leads WHERE deleted_at IS NULL) AS has_customer_message
FROM tenants
WHERE id = app_tenant() AND deleted_at IS NULL
"""

_RENAME = """
UPDATE tenants
SET name = %(name)s,
    config = COALESCE(config, '{}'::jsonb) || jsonb_build_object('city', CAST(%(city)s AS text), 'trade', CAST(%(trade)s AS text))
WHERE id = app_tenant() AND deleted_at IS NULL
"""

_PROFILE = f"""
INSERT INTO client_onboarding (tenant_id, status, business_name, city, trade)
VALUES (app_tenant(), 'needed', %(name)s, %(city)s, %(trade)s)
ON CONFLICT (tenant_id) DO UPDATE
SET business_name = EXCLUDED.business_name,
    city = EXCLUDED.city,
    trade = EXCLUDED.trade
WHERE client_onboarding.status = 'needed'
RETURNING {_COLUMNS}
"""

_CHOICE = f"""
UPDATE client_onboarding
SET offer_id = %(offer_id)s
WHERE tenant_id = app_tenant() AND status = 'needed'
RETURNING {_COLUMNS}
"""

_SKIP = f"""
INSERT INTO client_onboarding (tenant_id, status)
VALUES (app_tenant(), 'skipped')
ON CONFLICT (tenant_id) DO UPDATE
SET status = 'skipped'
WHERE client_onboarding.status <> 'completed'
RETURNING {_COLUMNS}
"""

_REOPEN = f"""
UPDATE client_onboarding
SET status = 'needed'
WHERE tenant_id = app_tenant() AND status = 'skipped'
RETURNING {_COLUMNS}
"""

_COMPLETE = f"""
UPDATE client_onboarding
SET status = 'completed', offer_id = %(offer_id)s, workflow_id = %(workflow_id)s
WHERE tenant_id = app_tenant() AND status = 'needed'
RETURNING {_COLUMNS}
"""


class OnboardingStore:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def read(self) -> dict | None:
        return _row(self._conn.execute(_READ).fetchone())

    def tenant_name(self) -> str:
        found = self._conn.execute(_NAME).fetchone()
        if found is None:
            return ""
        return str(found["name"] or "")

    def company_facts(self) -> dict:
        found = self._conn.execute(_COMPANY).fetchone()
        if found is None:
            return {"go_live": False, "vertical": "", "telephony": "", "has_customer_message": False}
        config = found["config"] if isinstance(found["config"], dict) else {}
        return {
            "go_live": bool(found["go_live"]),
            "vertical": str(found["vertical"] or ""),
            "telephony": str(config.get("telephony") or ""),
            "has_customer_message": bool(found["has_customer_message"]),
        }

    def rename(self, name: str, city: str, trade: str) -> None:
        self._conn.execute(_RENAME, {"name": name, "city": city, "trade": trade})

    def save_profile(self, name: str, city: str, trade: str) -> dict | None:
        found = self._conn.execute(_PROFILE, {"name": name, "city": city, "trade": trade}).fetchone()
        return _row(found)

    def save_choice(self, offer_id: str) -> dict | None:
        found = self._conn.execute(_CHOICE, {"offer_id": offer_id}).fetchone()
        return _row(found)

    def skip(self) -> dict | None:
        return _row(self._conn.execute(_SKIP).fetchone())

    def reopen(self) -> dict | None:
        return _row(self._conn.execute(_REOPEN).fetchone())

    def complete(self, offer_id: str, workflow_id: str) -> dict | None:
        params = {"offer_id": offer_id, "workflow_id": workflow_id}
        return _row(self._conn.execute(_COMPLETE, params).fetchone())


def _row(found: dict | None) -> dict | None:
    if found is None:
        return None
    row = dict(found)
    row["workflow_id"] = row.get("workflow_id") or ""
    return row
