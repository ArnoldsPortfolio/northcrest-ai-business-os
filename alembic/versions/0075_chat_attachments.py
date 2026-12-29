"""Chat attachments: photos, videos and documents sent in an assistant chat. Stored in Postgres like profile photos.

Revision ID: 0075_chat_attachments
Revises: 0074_booking_confirmation_text
"""

from alembic import op

revision = "0075_chat_attachments"
down_revision = "0074_booking_confirmation_text"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(_UPGRADE)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS chat_attachments")


# message_id has no foreign key: assistant_messages is partitioned by month.
_UPGRADE = """
CREATE TABLE chat_attachments (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  user_id uuid NOT NULL REFERENCES users(id),
  thread_id uuid REFERENCES assistant_threads(id),
  message_id uuid,
  filename text NOT NULL CHECK (length(filename) BETWEEN 1 AND 200),
  kind text NOT NULL CHECK (kind IN ('image', 'video', 'document')),
  content_type text NOT NULL,
  byte_size integer NOT NULL CHECK (byte_size > 0 AND byte_size <= 26214400),
  data bytea NOT NULL,
  text_excerpt text NOT NULL DEFAULT '',
  created_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX chat_attachments_thread ON chat_attachments (tenant_id, thread_id) WHERE deleted_at IS NULL;
CREATE INDEX chat_attachments_user ON chat_attachments (tenant_id, user_id, created_at DESC);
ALTER TABLE chat_attachments ENABLE ROW LEVEL SECURITY;
ALTER TABLE chat_attachments FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON chat_attachments
  USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant());
GRANT SELECT, INSERT, UPDATE, DELETE ON chat_attachments TO northcrest_app;
"""
