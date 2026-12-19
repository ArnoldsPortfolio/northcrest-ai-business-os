"""Business email dashboard: connected accounts, conversation threads, messages

Revision ID: 0045_mail_dashboard
Revises: 0044_meeting_category
"""

from alembic import op

revision = "0045_mail_dashboard"
down_revision = "0044_meeting_category"
branch_labels = None
depends_on = None

_TABLES = ("mail_accounts", "mail_threads", "mail_messages")


def upgrade() -> None:
    op.execute(_CREATE)
    for table in _TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
        op.execute(f"CREATE POLICY tenant_isolation ON {table} USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant())")
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO northcrest_app")
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO northcrest_worker")


def downgrade() -> None:
    for table in reversed(_TABLES):
        op.execute(f"DROP TABLE IF EXISTS {table}")


_CREATE = """
CREATE TABLE mail_accounts (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  label text NOT NULL CHECK (char_length(label) BETWEEN 1 AND 80),
  address text NOT NULL CHECK (char_length(address) BETWEEN 3 AND 200),
  provider text NOT NULL DEFAULT 'sample' CHECK (provider IN ('sample', 'gmail', 'outlook', 'imap')),
  last_synced_at timestamptz,
  sync_error text NOT NULL DEFAULT '' CHECK (char_length(sync_error) <= 300),
  created_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE UNIQUE INDEX mail_accounts_address ON mail_accounts (tenant_id, lower(address)) WHERE deleted_at IS NULL;

CREATE TABLE mail_threads (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  account_id uuid NOT NULL REFERENCES mail_accounts(id),
  subject text NOT NULL CHECK (char_length(subject) BETWEEN 1 AND 300),
  summary text NOT NULL DEFAULT '' CHECK (char_length(summary) <= 600),
  contact_name text NOT NULL DEFAULT '' CHECK (char_length(contact_name) <= 120),
  contact_email text NOT NULL CHECK (char_length(contact_email) BETWEEN 3 AND 200),
  category text NOT NULL DEFAULT 'General correspondence' CHECK (char_length(category) <= 40),
  priority text NOT NULL DEFAULT 'normal' CHECK (priority IN ('urgent', 'high', 'normal', 'low')),
  priority_reason text NOT NULL DEFAULT '' CHECK (char_length(priority_reason) <= 300),
  status text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'waiting', 'snoozed', 'resolved')),
  needs_reply boolean NOT NULL DEFAULT false,
  owner_id uuid REFERENCES users(id),
  follow_up_at timestamptz,
  snoozed_until timestamptz,
  last_message_at timestamptz NOT NULL DEFAULT now(),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX mail_threads_tenant_recent ON mail_threads (tenant_id, last_message_at DESC);
CREATE INDEX mail_threads_tenant_status ON mail_threads (tenant_id, status);
CREATE TRIGGER mail_threads_updated BEFORE UPDATE ON mail_threads
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TABLE mail_messages (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  thread_id uuid NOT NULL REFERENCES mail_threads(id) ON DELETE CASCADE,
  direction text NOT NULL CHECK (direction IN ('in', 'out')),
  from_name text NOT NULL DEFAULT '',
  from_email text NOT NULL,
  to_email text NOT NULL,
  body text NOT NULL CHECK (char_length(body) BETWEEN 1 AND 20000),
  attachments text[] NOT NULL DEFAULT '{}',
  delivered boolean NOT NULL DEFAULT false,
  sent_at timestamptz NOT NULL DEFAULT now(),
  created_by uuid REFERENCES users(id)
);
CREATE INDEX mail_messages_thread ON mail_messages (thread_id, sent_at);
"""
