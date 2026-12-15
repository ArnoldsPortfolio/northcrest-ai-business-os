"""Manual marketing spend. Ad-platform pulls are not this table."""

from alembic import op

revision = "0019_marketing_spend"
down_revision = "0018_import_batches"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(_CREATE)
    op.execute("ALTER TABLE marketing_spend ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE marketing_spend FORCE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON marketing_spend")
    op.execute(
        "CREATE POLICY tenant_isolation ON marketing_spend "
        "USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant())"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON marketing_spend TO northcrest_app")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON marketing_spend TO northcrest_worker")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS marketing_spend")


_CREATE = """
CREATE TABLE marketing_spend (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  channel text NOT NULL,
  campaign text NOT NULL DEFAULT '',
  spent_on date NOT NULL,
  amount numeric(14, 2) NOT NULL CHECK (amount >= 0),
  note text NOT NULL DEFAULT '',
  origin text NOT NULL DEFAULT 'manual' CHECK (origin IN ('manual', 'csv')),
  external_id text,
  created_by uuid,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE UNIQUE INDEX marketing_spend_external
  ON marketing_spend (tenant_id, external_id)
  WHERE external_id IS NOT NULL AND deleted_at IS NULL;
CREATE INDEX marketing_spend_day ON marketing_spend (tenant_id, spent_on DESC) WHERE deleted_at IS NULL;
"""
