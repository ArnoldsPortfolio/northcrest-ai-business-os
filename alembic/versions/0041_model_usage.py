"""model usage: one row per call to the language model, so cost per chat turn can be measured

Revision ID: 0041_model_usage
Revises: 0040_forms_marketing
"""

from alembic import op

revision = "0041_model_usage"
down_revision = "0040_forms_marketing"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
CREATE TABLE model_usage (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  turn_id uuid NOT NULL,
  thread_id uuid,
  kind text NOT NULL CHECK (kind IN ('reply', 'followups')),
  model text NOT NULL DEFAULT '',
  prompt_tokens integer NOT NULL DEFAULT 0,
  completion_tokens integer NOT NULL DEFAULT 0,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX model_usage_recent ON model_usage (tenant_id, created_at DESC);
ALTER TABLE model_usage ENABLE ROW LEVEL SECURITY;
ALTER TABLE model_usage FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON model_usage USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant());
GRANT SELECT, INSERT ON model_usage TO northcrest_app;
GRANT SELECT, INSERT, DELETE ON model_usage TO northcrest_worker;
"""
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS model_usage CASCADE")
