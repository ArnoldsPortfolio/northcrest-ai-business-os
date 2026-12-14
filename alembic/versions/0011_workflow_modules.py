"""Tenant entitlements for F2–F23. The app role can read. Only the platform role can write.

The revision id stays 0011_workflow_modules. Databases already at this revision, including
staging, do not run this body again. The role they already have stays. Rotate its password
with ALTER ROLE outside of git. A new database creates the role with no password unless
NORTHCREST_PLATFORM_DB_PASSWORD is set for this run.
"""

import os

from alembic import op
from sqlalchemy import text

revision = "0011_workflow_modules"
down_revision = "0010_workflow_step_settings"
branch_labels = None
depends_on = None

_TABLE = "tenant_workflow_modules"
_PASSWORD_SETTING = "northcrest.platform_db_password"


def upgrade() -> None:
    _ensure_platform_role()
    op.execute(_CREATE)
    op.execute(f"ALTER TABLE {_TABLE} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {_TABLE} FORCE ROW LEVEL SECURITY")
    op.execute(_POLICIES)
    op.execute(_GRANTS)
    op.execute(_BACKFILL)


def downgrade() -> None:
    op.execute(f"DROP TABLE IF EXISTS {_TABLE}")


def _ensure_platform_role() -> None:
    password = os.environ.get("NORTHCREST_PLATFORM_DB_PASSWORD", "").strip()
    if not password:
        op.execute(_ROLE_WITHOUT_PASSWORD)
        return
    _create_platform_role_with_password(password)


def _create_platform_role_with_password(password: str) -> None:
    bind = op.get_bind()
    bind.execute(
        text("SELECT set_config(:name, :password, true)"),
        {"name": _PASSWORD_SETTING, "password": password},
    ).close()
    bind.execute(text(_ROLE_FROM_SETTING))


_ROLE_WITHOUT_PASSWORD = """
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'northcrest_platform') THEN
    CREATE ROLE northcrest_platform LOGIN NOSUPERUSER NOBYPASSRLS;
  END IF;
END $$;
GRANT USAGE ON SCHEMA public TO northcrest_platform;
"""

# The password is a transaction-local setting, not a literal in this file.
_ROLE_FROM_SETTING = """
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'northcrest_platform') THEN
    EXECUTE format(
      'CREATE ROLE northcrest_platform LOGIN PASSWORD %L NOSUPERUSER NOBYPASSRLS',
      current_setting('northcrest.platform_db_password')
    );
  END IF;
END $$;
GRANT USAGE ON SCHEMA public TO northcrest_platform;
"""

_CREATE = """
CREATE TABLE tenant_workflow_modules (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  module_key text NOT NULL CHECK (module_key ~ '^F([2-9]|1[0-9]|2[0-3])$'),
  enabled boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, module_key)
);
CREATE INDEX tenant_workflow_modules_tenant
  ON tenant_workflow_modules (tenant_id, module_key);
CREATE TRIGGER tenant_workflow_modules_updated BEFORE UPDATE ON tenant_workflow_modules
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();
"""

_POLICIES = """
CREATE POLICY tenant_read ON tenant_workflow_modules
  FOR SELECT TO northcrest_app
  USING (tenant_id = app_tenant());
CREATE POLICY platform_write ON tenant_workflow_modules
  FOR ALL TO northcrest_platform
  USING (true)
  WITH CHECK (true);
"""

_GRANTS = """
GRANT SELECT ON tenant_workflow_modules TO northcrest_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON tenant_workflow_modules TO northcrest_platform;
"""

# Summit Peak starts with a few modules on so the desk can show a mixed picker.
# Every other tenant starts with F2–F23 off. F1 is not a row.
_BACKFILL = """
INSERT INTO tenant_workflow_modules (tenant_id, module_key, enabled)
SELECT t.id, m.module_key,
  t.slug = 'summit-peak' AND m.module_key IN ('F2', 'F4', 'F5', 'F12', 'F19')
FROM tenants t
CROSS JOIN (
  VALUES
    ('F2'), ('F3'), ('F4'), ('F5'), ('F6'), ('F7'), ('F8'), ('F9'), ('F10'),
    ('F11'), ('F12'), ('F13'), ('F14'), ('F15'), ('F16'), ('F17'), ('F18'),
    ('F19'), ('F20'), ('F21'), ('F22'), ('F23')
) AS m(module_key)
WHERE t.deleted_at IS NULL
ON CONFLICT (tenant_id, module_key) DO NOTHING;
"""
