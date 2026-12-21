"""Per-company outbound email and SMS counts for the pilot caps

Revision ID: 0055_pilot_usage
Revises: 0054_self_signup
"""

from alembic import op

revision = "0055_pilot_usage"
down_revision = "0054_self_signup"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
CREATE TABLE pilot_outbound_usage (
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  channel text NOT NULL CHECK (channel IN ('email', 'sms')),
  period_start date NOT NULL,
  sent_count integer NOT NULL DEFAULT 0,
  PRIMARY KEY (tenant_id, channel, period_start)
);
ALTER TABLE pilot_outbound_usage ENABLE ROW LEVEL SECURITY;
ALTER TABLE pilot_outbound_usage FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON pilot_outbound_usage
  USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant());
GRANT SELECT, INSERT, UPDATE ON pilot_outbound_usage TO northcrest_app;
GRANT SELECT, INSERT, UPDATE ON pilot_outbound_usage TO northcrest_worker;
"""
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS pilot_outbound_usage")
