"""One open subscription Checkout Session per company.

Revision ID: 0070_sub_checkout_sessions
Revises: 0069_invoice_checkout_sessions
"""

from alembic import op

revision = "0070_sub_checkout_sessions"
down_revision = "0069_invoice_checkout_sessions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(_UPGRADE)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS subscription_checkout_sessions")


_UPGRADE = """
CREATE TABLE subscription_checkout_sessions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  generation integer NOT NULL CHECK (generation > 0),
  plan_tier text NOT NULL CHECK (plan_tier IN ('tier_1', 'tier_2', 'tier_3')),
  stripe_session_id text NOT NULL DEFAULT '',
  checkout_url text NOT NULL DEFAULT '',
  status text NOT NULL CHECK (status IN ('creating', 'open', 'expired', 'complete')),
  expires_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, generation)
);
CREATE UNIQUE INDEX subscription_checkout_one_live
  ON subscription_checkout_sessions (tenant_id)
  WHERE status IN ('creating', 'open');
CREATE TRIGGER subscription_checkout_sessions_updated BEFORE UPDATE ON subscription_checkout_sessions
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();
ALTER TABLE subscription_checkout_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE subscription_checkout_sessions FORCE ROW LEVEL SECURITY;
CREATE POLICY platform_all ON subscription_checkout_sessions
  FOR ALL TO northcrest_platform
  USING (true) WITH CHECK (true);
GRANT SELECT, INSERT, UPDATE, DELETE ON subscription_checkout_sessions TO northcrest_platform;
"""
