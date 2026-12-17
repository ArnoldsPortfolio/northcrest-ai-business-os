"""approval binding: each proposal carries a hash of what the owner saw, an expiry, and an optional snooze

Revision ID: 0028_approval_binding
Revises: 0027_briefing_email
"""

from alembic import op

revision = "0028_approval_binding"
down_revision = "0027_briefing_email"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
ALTER TABLE assistant_actions
  ADD COLUMN payload_hash text NOT NULL DEFAULT '',
  ADD COLUMN expires_at timestamptz NOT NULL DEFAULT now() + interval '24 hours',
  ADD COLUMN deferred_until timestamptz;
ALTER TABLE action_log ADD COLUMN idempotency_key text;
CREATE INDEX action_log_key ON action_log (tenant_id, idempotency_key, created_at DESC) WHERE idempotency_key IS NOT NULL;
ALTER TABLE assistant_actions DROP CONSTRAINT IF EXISTS assistant_actions_status_check;
ALTER TABLE assistant_actions
  ADD CONSTRAINT assistant_actions_status_check CHECK (status IN ('proposed', 'done', 'failed', 'cancelled', 'expired'));
"""
    )


def downgrade() -> None:
    op.execute("ALTER TABLE action_log DROP COLUMN IF EXISTS idempotency_key")
    op.execute("UPDATE assistant_actions SET status = 'cancelled' WHERE status = 'expired'")
    op.execute("ALTER TABLE assistant_actions DROP CONSTRAINT IF EXISTS assistant_actions_status_check")
    op.execute(
        "ALTER TABLE assistant_actions ADD CONSTRAINT assistant_actions_status_check CHECK (status IN ('proposed', 'done', 'failed', 'cancelled'))"
    )
    op.execute("ALTER TABLE assistant_actions DROP COLUMN IF EXISTS deferred_until, DROP COLUMN IF EXISTS expires_at, DROP COLUMN IF EXISTS payload_hash")
