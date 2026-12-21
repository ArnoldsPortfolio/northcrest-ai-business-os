"""Monthly voice minutes on the same usage row as email and SMS.

Revision ID: 0063_voice_minute_caps
Revises: 0062_tenant_sms_onboarding
"""

from alembic import op

revision = "0063_voice_minute_caps"
down_revision = "0062_tenant_sms_onboarding"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
ALTER TABLE tenant_quotas
  ADD COLUMN monthly_voice_minute_limit integer
  CHECK (monthly_voice_minute_limit IS NULL OR monthly_voice_minute_limit >= 0);
DO $$
DECLARE
  constraint_name text;
BEGIN
  SELECT con.conname INTO constraint_name
  FROM pg_constraint con
  JOIN pg_class rel ON rel.oid = con.conrelid
  JOIN pg_namespace nsp ON nsp.oid = rel.relnamespace
  WHERE nsp.nspname = 'public'
    AND rel.relname = 'pilot_outbound_usage'
    AND con.contype = 'c'
    AND pg_get_constraintdef(con.oid) ILIKE '%channel%';
  IF constraint_name IS NOT NULL THEN
    EXECUTE format('ALTER TABLE pilot_outbound_usage DROP CONSTRAINT %I', constraint_name);
  END IF;
END $$;
ALTER TABLE pilot_outbound_usage
  ADD CONSTRAINT pilot_outbound_usage_channel_check
  CHECK (channel IN ('email', 'sms', 'voice'));
"""
    )


def downgrade() -> None:
    op.execute("DELETE FROM pilot_outbound_usage WHERE channel = 'voice'")
    op.execute("ALTER TABLE pilot_outbound_usage DROP CONSTRAINT IF EXISTS pilot_outbound_usage_channel_check")
    op.execute(
        """
ALTER TABLE pilot_outbound_usage
  ADD CONSTRAINT pilot_outbound_usage_channel_check
  CHECK (channel IN ('email', 'sms'))
"""
    )
    op.execute("ALTER TABLE tenant_quotas DROP COLUMN IF EXISTS monthly_voice_minute_limit")
