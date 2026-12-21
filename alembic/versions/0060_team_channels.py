"""Department channels, job and customer threads, and teammate SMS fallback routes.

Revision ID: 0060_team_channels
Revises: 0059_automation_schedule
"""

from alembic import op

revision = "0060_team_channels"
down_revision = "0059_automation_schedule"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(_UPGRADE)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS team_sms_thread_routes")
    op.execute("DROP TABLE IF EXISTS team_messages")
    op.execute("DROP TABLE IF EXISTS team_threads")
    op.execute("DROP TABLE IF EXISTS team_member_settings")
    op.execute("DROP TABLE IF EXISTS team_channels")


_UPGRADE = """
CREATE TABLE team_channels (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  slug text NOT NULL CHECK (slug ~ '^[a-z0-9][a-z0-9-]{0,31}$'),
  name text NOT NULL CHECK (char_length(name) BETWEEN 1 AND 40),
  kind text NOT NULL CHECK (kind IN ('department', 'custom')),
  created_by uuid REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, slug)
);
CREATE TRIGGER team_channels_updated BEFORE UPDATE ON team_channels
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();
ALTER TABLE team_channels ENABLE ROW LEVEL SECURITY;
ALTER TABLE team_channels FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON team_channels
  USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant());
GRANT SELECT, INSERT, UPDATE ON team_channels TO northcrest_app;

CREATE TABLE team_threads (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  entity_type text NOT NULL CHECK (entity_type IN ('channel', 'customer', 'job')),
  entity_id uuid NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, entity_type, entity_id)
);
CREATE TRIGGER team_threads_updated BEFORE UPDATE ON team_threads
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();
ALTER TABLE team_threads ENABLE ROW LEVEL SECURITY;
ALTER TABLE team_threads FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON team_threads
  USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant());
GRANT SELECT, INSERT, UPDATE ON team_threads TO northcrest_app;

CREATE TABLE team_messages (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  thread_id uuid NOT NULL REFERENCES team_threads(id),
  author_user_id uuid NOT NULL REFERENCES users(id),
  body text NOT NULL CHECK (char_length(body) BETWEEN 1 AND 2000),
  mentioned_user_ids uuid[] NOT NULL DEFAULT '{}',
  source text NOT NULL CHECK (source IN ('desk', 'sms')),
  sms_log jsonb NOT NULL DEFAULT '[]'::jsonb,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX team_messages_thread ON team_messages (tenant_id, thread_id, created_at);
ALTER TABLE team_messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE team_messages FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON team_messages
  USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant());
GRANT SELECT, INSERT ON team_messages TO northcrest_app;

CREATE TABLE team_member_settings (
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  user_id uuid NOT NULL REFERENCES users(id),
  phone text NOT NULL DEFAULT '',
  sms_fallback_enabled boolean NOT NULL DEFAULT false,
  updated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, user_id)
);
CREATE UNIQUE INDEX team_member_settings_phone
  ON team_member_settings (tenant_id, phone) WHERE phone <> '';
CREATE TRIGGER team_member_settings_updated BEFORE UPDATE ON team_member_settings
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();
ALTER TABLE team_member_settings ENABLE ROW LEVEL SECURITY;
ALTER TABLE team_member_settings FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON team_member_settings
  USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant());
GRANT SELECT, INSERT, UPDATE ON team_member_settings TO northcrest_app;

CREATE TABLE team_sms_thread_routes (
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  phone text NOT NULL CHECK (phone <> ''),
  user_id uuid NOT NULL REFERENCES users(id),
  thread_id uuid NOT NULL REFERENCES team_threads(id),
  updated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, phone)
);
CREATE INDEX team_sms_thread_routes_user ON team_sms_thread_routes (tenant_id, user_id);
CREATE TRIGGER team_sms_thread_routes_updated BEFORE UPDATE ON team_sms_thread_routes
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();
ALTER TABLE team_sms_thread_routes ENABLE ROW LEVEL SECURITY;
ALTER TABLE team_sms_thread_routes FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON team_sms_thread_routes
  USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant());
GRANT SELECT, INSERT, UPDATE, DELETE ON team_sms_thread_routes TO northcrest_app;
"""
