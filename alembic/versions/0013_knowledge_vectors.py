"""pgvector chunks for FAQ answers. One row is one tenant's text."""

from alembic import op

revision = "0013_knowledge_vectors"
down_revision = "0012_workflow_specs"
branch_labels = None
depends_on = None

_TABLE = "knowledge_chunks"


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute(_CREATE)
    op.execute(f"ALTER TABLE {_TABLE} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {_TABLE} FORCE ROW LEVEL SECURITY")
    op.execute(_POLICY)
    op.execute(_GRANTS)


def downgrade() -> None:
    op.execute(f"DROP TABLE IF EXISTS {_TABLE}")


_CREATE = """
CREATE TABLE knowledge_chunks (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  body text NOT NULL,
  embedding vector(32) NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX knowledge_chunks_tenant ON knowledge_chunks (tenant_id) WHERE deleted_at IS NULL;
"""

_POLICY = """
DROP POLICY IF EXISTS tenant_isolation ON knowledge_chunks;
CREATE POLICY tenant_isolation ON knowledge_chunks
  USING (tenant_id = app_tenant() AND deleted_at IS NULL)
  WITH CHECK (tenant_id = app_tenant());
"""

_GRANTS = """
GRANT SELECT, INSERT, UPDATE, DELETE ON knowledge_chunks TO northcrest_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON knowledge_chunks TO northcrest_worker;
"""
