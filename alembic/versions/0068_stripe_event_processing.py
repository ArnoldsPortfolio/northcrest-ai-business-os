"""Stripe webhook events distinguish processing from done so a crash can be retried.

Revision ID: 0068_stripe_event_processing
Revises: 0065_user_avatars
"""

from alembic import op

revision = "0068_stripe_event_processing"
down_revision = "0065_user_avatars"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(_UPGRADE)


def downgrade() -> None:
    op.execute(
        """
ALTER TABLE stripe_events DROP CONSTRAINT IF EXISTS stripe_events_status_check;
ALTER TABLE stripe_events DROP COLUMN IF EXISTS finished_at;
ALTER TABLE stripe_events DROP COLUMN IF EXISTS claimed_at;
ALTER TABLE stripe_events DROP COLUMN IF EXISTS status;
"""
    )


_UPGRADE = """
ALTER TABLE stripe_events
  ADD COLUMN status text NOT NULL DEFAULT 'processing',
  ADD COLUMN claimed_at timestamptz NOT NULL DEFAULT now(),
  ADD COLUMN finished_at timestamptz;
ALTER TABLE stripe_events
  ADD CONSTRAINT stripe_events_status_check
  CHECK (status IN ('processing', 'done', 'failed'));

-- A finished handler already wrote result. Those rows stay ignored on retry.
UPDATE stripe_events
  SET status = 'done',
      finished_at = COALESCE(finished_at, received_at)
  WHERE result <> '';

-- An empty result is a claim that never finished: a crash, or a handler still running
-- during deploy. Mark failed so Stripe's retry can apply the event.
UPDATE stripe_events
  SET status = 'failed'
  WHERE result = '';
"""
