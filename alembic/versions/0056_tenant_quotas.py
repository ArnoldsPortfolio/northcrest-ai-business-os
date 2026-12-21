"""Per-company pilot quota overrides. Null means use the global env default.

Revision ID: 0056_tenant_quotas
Revises: 0055_pilot_usage
"""

from alembic import op

revision = "0056_tenant_quotas"
down_revision = "0055_pilot_usage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
CREATE TABLE tenant_quotas (
  tenant_id uuid PRIMARY KEY REFERENCES tenants(id),
  daily_token_limit integer,
  monthly_token_limit integer,
  monthly_email_limit integer,
  monthly_sms_limit integer,
  updated_at timestamptz NOT NULL DEFAULT now(),
  CHECK (daily_token_limit IS NULL OR daily_token_limit >= 0),
  CHECK (monthly_token_limit IS NULL OR monthly_token_limit >= 0),
  CHECK (monthly_email_limit IS NULL OR monthly_email_limit >= 0),
  CHECK (monthly_sms_limit IS NULL OR monthly_sms_limit >= 0)
);
ALTER TABLE tenant_quotas ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant_quotas FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_read ON tenant_quotas
  FOR SELECT TO northcrest_app
  USING (tenant_id = app_tenant());
CREATE POLICY worker_read ON tenant_quotas
  FOR SELECT TO northcrest_worker
  USING (tenant_id = app_tenant());
CREATE POLICY platform_all ON tenant_quotas
  FOR ALL TO northcrest_platform
  USING (true) WITH CHECK (true);
GRANT SELECT ON tenant_quotas TO northcrest_app;
GRANT SELECT ON tenant_quotas TO northcrest_worker;
GRANT SELECT, INSERT, UPDATE ON tenant_quotas TO northcrest_platform;
GRANT SELECT ON tenants TO northcrest_platform;
CREATE POLICY platform_read_tenants ON tenants
  FOR SELECT TO northcrest_platform
  USING (deleted_at IS NULL);
"""
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS platform_read_tenants ON tenants")
    op.execute("DROP TABLE IF EXISTS tenant_quotas")
