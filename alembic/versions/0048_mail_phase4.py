"""Email phase 4: your own categories, quick replies, suggested tasks

Revision ID: 0048_mail_phase4
Revises: 0047_mail_team
"""

from alembic import op

revision = "0048_mail_phase4"
down_revision = "0047_mail_team"
branch_labels = None
depends_on = None

_TABLES = ("mail_categories", "mail_templates", "mail_tasks")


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
    op.execute("ALTER TABLE mail_threads DROP COLUMN IF EXISTS category_manual")


_CREATE = """
ALTER TABLE mail_threads ADD COLUMN category_manual boolean NOT NULL DEFAULT false;

CREATE TABLE mail_categories (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  name text NOT NULL CHECK (char_length(name) BETWEEN 1 AND 40),
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX mail_categories_name ON mail_categories (tenant_id, lower(name));

CREATE TABLE mail_templates (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  name text NOT NULL CHECK (char_length(name) BETWEEN 1 AND 60),
  body text NOT NULL CHECK (char_length(body) BETWEEN 1 AND 4000),
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX mail_templates_name ON mail_templates (tenant_id, lower(name));

CREATE TABLE mail_tasks (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  thread_id uuid NOT NULL REFERENCES mail_threads(id) ON DELETE CASCADE,
  title text NOT NULL CHECK (char_length(title) BETWEEN 1 AND 200),
  due_at timestamptz,
  owner_id uuid REFERENCES users(id),
  status text NOT NULL DEFAULT 'suggested' CHECK (status IN ('suggested', 'open', 'done', 'dismissed')),
  source_text text NOT NULL DEFAULT '' CHECK (char_length(source_text) <= 600),
  created_at timestamptz NOT NULL DEFAULT now(),
  completed_at timestamptz
);
CREATE INDEX mail_tasks_thread ON mail_tasks (thread_id, created_at);
CREATE UNIQUE INDEX mail_tasks_once ON mail_tasks (thread_id, lower(title));
"""
