"""Email teamwork: internal notes, assignment and status history, last-visit marker

Revision ID: 0047_mail_team
Revises: 0046_mail_priority_followups
"""

from alembic import op

revision = "0047_mail_team"
down_revision = "0046_mail_priority_followups"
branch_labels = None
depends_on = None

_TABLES = ("mail_notes", "mail_events", "mail_visits")


def upgrade() -> None:
    op.execute(_CREATE)
    for table in _TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY tenant_isolation ON {table} USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant())")
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO northcrest_app")
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO northcrest_worker")


def downgrade() -> None:
    for table in reversed(_TABLES):
        op.execute(f"DROP TABLE IF EXISTS {table}")


_CREATE = """
CREATE TABLE mail_notes (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  thread_id uuid NOT NULL REFERENCES mail_threads(id) ON DELETE CASCADE,
  author_id uuid REFERENCES users(id),
  body text NOT NULL CHECK (char_length(body) BETWEEN 1 AND 4000),
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX mail_notes_thread ON mail_notes (thread_id, created_at);

CREATE TABLE mail_events (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  thread_id uuid NOT NULL REFERENCES mail_threads(id) ON DELETE CASCADE,
  actor_id uuid REFERENCES users(id),
  kind text NOT NULL CHECK (kind IN ('assigned', 'status', 'priority', 'message')),
  detail text NOT NULL CHECK (char_length(detail) BETWEEN 1 AND 300),
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX mail_events_thread ON mail_events (thread_id, created_at);

CREATE TABLE mail_visits (
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  user_id uuid NOT NULL REFERENCES users(id),
  since_at timestamptz NOT NULL,
  last_active_at timestamptz NOT NULL,
  PRIMARY KEY (tenant_id, user_id)
);
"""
