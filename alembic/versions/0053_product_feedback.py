"""Product feedback from signed-in desk users: rating, category, and a required message

Revision ID: 0053_product_feedback
Revises: 0052_auth_hardening
"""

from alembic import op

revision = "0053_product_feedback"
down_revision = "0052_auth_hardening"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(_UPGRADE)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS product_feedback")


_UPGRADE = """
CREATE TABLE product_feedback (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  user_id uuid NOT NULL REFERENCES users(id),
  rating smallint CHECK (rating IS NULL OR rating BETWEEN 1 AND 5),
  category text NOT NULL DEFAULT 'general'
    CHECK (category IN ('general', 'feature_idea', 'bug_report', 'experience')),
  message text NOT NULL CHECK (char_length(message) BETWEEN 5 AND 2000),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX product_feedback_tenant_created ON product_feedback (tenant_id, created_at DESC) WHERE deleted_at IS NULL;
CREATE INDEX product_feedback_user_created ON product_feedback (tenant_id, user_id, created_at DESC) WHERE deleted_at IS NULL;
CREATE TRIGGER product_feedback_updated BEFORE UPDATE ON product_feedback
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();
ALTER TABLE product_feedback ENABLE ROW LEVEL SECURITY;
ALTER TABLE product_feedback FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON product_feedback
  USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant());
GRANT SELECT, INSERT, UPDATE, DELETE ON product_feedback TO northcrest_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON product_feedback TO northcrest_worker;
"""
