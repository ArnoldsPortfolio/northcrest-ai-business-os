"""Plan tier, feature-flag overrides, and Stripe subscription ids per company.

Revision ID: 0058_plan_entitlements
Revises: 0057_self_signup_modules
"""

from alembic import op

revision = "0058_plan_entitlements"
down_revision = "0057_self_signup_modules"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
CREATE TABLE tenant_entitlements (
  tenant_id uuid PRIMARY KEY REFERENCES tenants(id),
  plan_tier text NOT NULL DEFAULT 'pilot'
    CHECK (plan_tier IN ('pilot', 'tier_1', 'tier_2', 'tier_3')),
  feature_overrides jsonb NOT NULL DEFAULT '{}'::jsonb,
  stripe_customer_id text,
  stripe_subscription_id text,
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX tenant_entitlements_stripe_customer
  ON tenant_entitlements (stripe_customer_id)
  WHERE stripe_customer_id IS NOT NULL;
ALTER TABLE tenant_entitlements ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant_entitlements FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_read ON tenant_entitlements
  FOR SELECT TO northcrest_app
  USING (tenant_id = app_tenant());
CREATE POLICY worker_read ON tenant_entitlements
  FOR SELECT TO northcrest_worker
  USING (tenant_id = app_tenant());
CREATE POLICY platform_all ON tenant_entitlements
  FOR ALL TO northcrest_platform
  USING (true) WITH CHECK (true);
GRANT SELECT ON tenant_entitlements TO northcrest_app;
GRANT SELECT ON tenant_entitlements TO northcrest_worker;
GRANT SELECT, INSERT, UPDATE ON tenant_entitlements TO northcrest_platform;
INSERT INTO tenant_entitlements (tenant_id, plan_tier)
  SELECT id, 'tier_3' FROM tenants WHERE deleted_at IS NULL;
"""
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS tenant_entitlements")
