"""Subscription status on the company plan, and a ledger of Stripe event ids.

Revision ID: 0063_saas_subscription
Revises: 0062_tenant_sms_onboarding
"""

from alembic import op

revision = "0063_saas_subscription"
down_revision = "0062_tenant_sms_onboarding"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(_UPGRADE)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS stripe_events")
    op.execute("ALTER TABLE tenant_entitlements DROP CONSTRAINT IF EXISTS tenant_entitlements_subscription_status_check")
    op.execute("ALTER TABLE tenant_entitlements DROP COLUMN IF EXISTS subscription_status")


_UPGRADE = """
ALTER TABLE tenant_entitlements
  ADD COLUMN subscription_status text NOT NULL DEFAULT 'none';
ALTER TABLE tenant_entitlements
  ADD CONSTRAINT tenant_entitlements_subscription_status_check
  CHECK (subscription_status IN (
    'none', 'incomplete', 'trialing', 'active', 'past_due', 'canceled', 'unpaid', 'incomplete_expired'
  ));
UPDATE tenant_entitlements
  SET subscription_status = 'active'
  WHERE stripe_subscription_id IS NOT NULL
    AND plan_tier IN ('tier_1', 'tier_2', 'tier_3');

CREATE TABLE stripe_events (
  event_id text PRIMARY KEY,
  event_type text NOT NULL,
  result text NOT NULL DEFAULT '',
  received_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE stripe_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE stripe_events FORCE ROW LEVEL SECURITY;
CREATE POLICY platform_all ON stripe_events
  FOR ALL TO northcrest_platform
  USING (true) WITH CHECK (true);
GRANT SELECT, INSERT, UPDATE, DELETE ON stripe_events TO northcrest_platform;
"""
