"""Conversation-core transfer status, one row per call id.

Revision ID: 0071_receptionist_call_transfers
Revises: 0065_user_avatars

This stack's migration head is 0065. The number is after 0070 so it does not
collide with open Stripe checkout migrations. When this stack rebases onto
main, point down_revision at the then-current head.
"""

from alembic import op

revision = "0071_receptionist_call_transfers"
down_revision = "0065_user_avatars"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
CREATE TABLE receptionist_call_transfers (
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  call_sid text NOT NULL,
  status text NOT NULL CHECK (status IN ('requested', 'ringing', 'accepted', 'failed')),
  reason text NOT NULL DEFAULT '',
  summary text NOT NULL DEFAULT '',
  callback_number text NOT NULL DEFAULT '',
  answered boolean NOT NULL DEFAULT false,
  saved boolean NOT NULL DEFAULT false,
  failure_reason text NOT NULL DEFAULT '',
  operator_message text NOT NULL DEFAULT '',
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (call_sid)
);
CREATE INDEX receptionist_call_transfers_tenant ON receptionist_call_transfers (tenant_id, created_at DESC);
CREATE TRIGGER receptionist_call_transfers_updated BEFORE UPDATE ON receptionist_call_transfers
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();
ALTER TABLE receptionist_call_transfers ENABLE ROW LEVEL SECURITY;
ALTER TABLE receptionist_call_transfers FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON receptionist_call_transfers
  USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant());
GRANT SELECT, INSERT, UPDATE, DELETE ON receptionist_call_transfers TO northcrest_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON receptionist_call_transfers TO northcrest_worker;
"""
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS receptionist_call_transfers")
