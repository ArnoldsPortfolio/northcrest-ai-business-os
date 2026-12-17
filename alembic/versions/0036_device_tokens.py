"""phone push notifications: one row per signed-in phone

Revision ID: 0036_device_tokens
Revises: 0035_crm_connections
"""

from alembic import op

revision = "0036_device_tokens"
down_revision = "0035_crm_connections"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
CREATE TABLE device_tokens (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  user_id uuid NOT NULL REFERENCES users(id),
  platform text NOT NULL CHECK (platform IN ('ios')),
  token text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  last_seen_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE UNIQUE INDEX device_tokens_live ON device_tokens (token) WHERE deleted_at IS NULL;
CREATE INDEX device_tokens_user ON device_tokens (tenant_id, user_id) WHERE deleted_at IS NULL;
ALTER TABLE device_tokens ENABLE ROW LEVEL SECURITY;
ALTER TABLE device_tokens FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON device_tokens USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant());
GRANT SELECT, INSERT, UPDATE, DELETE ON device_tokens TO northcrest_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON device_tokens TO northcrest_worker;

-- A phone can sign in to a different company. The old claim on its token is released across companies
-- without letting one company read another's rows.
CREATE FUNCTION app_release_device_token(p_token text) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = public AS
$$ UPDATE device_tokens SET deleted_at = now() WHERE token = p_token AND deleted_at IS NULL $$;
GRANT EXECUTE ON FUNCTION app_release_device_token(text) TO northcrest_app;
"""
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS app_release_device_token(text)")
    op.execute("DROP TABLE IF EXISTS device_tokens")
