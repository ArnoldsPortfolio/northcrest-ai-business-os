"""Personal profile photos. One image per user, stored in Postgres so a restart keeps it.

Revision ID: 0063_user_avatars
Revises: 0062_tenant_sms_onboarding
"""

from alembic import op

revision = "0063_user_avatars"
down_revision = "0062_tenant_sms_onboarding"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(_UPGRADE)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS user_avatars")


_UPGRADE = """
CREATE TABLE user_avatars (
  user_id uuid PRIMARY KEY REFERENCES users(id),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  content_type text NOT NULL CHECK (content_type IN ('image/jpeg', 'image/png', 'image/webp')),
  image bytea NOT NULL,
  byte_size integer NOT NULL CHECK (byte_size > 0 AND byte_size <= 5242880),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX user_avatars_tenant ON user_avatars (tenant_id);
CREATE TRIGGER user_avatars_updated BEFORE UPDATE ON user_avatars
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();
ALTER TABLE user_avatars ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_avatars FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON user_avatars
  USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant());
GRANT SELECT, INSERT, UPDATE, DELETE ON user_avatars TO northcrest_app;
"""
