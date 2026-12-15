"""Owner first-run for a company. Existing companies are marked skipped so their desk does not change."""

from alembic import op

revision = "0015_client_onboarding"
down_revision = "0014_embedding_dimensions"
branch_labels = None
depends_on = None

_TABLE = "client_onboarding"


def upgrade() -> None:
    op.execute(_CREATE)
    op.execute(f"ALTER TABLE {_TABLE} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {_TABLE} FORCE ROW LEVEL SECURITY")
    op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {_TABLE}")
    op.execute(
        f"CREATE POLICY tenant_isolation ON {_TABLE} "
        "USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant())"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {_TABLE} TO northcrest_app")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {_TABLE} TO northcrest_worker")
    op.execute(_BACKFILL)


def downgrade() -> None:
    op.execute(f"DROP TABLE IF EXISTS {_TABLE}")


_CREATE = """
CREATE TABLE client_onboarding (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL UNIQUE REFERENCES tenants(id),
  status text NOT NULL DEFAULT 'needed' CHECK (status IN ('needed', 'completed', 'skipped')),
  business_name text NOT NULL DEFAULT '',
  city text NOT NULL DEFAULT '',
  trade text NOT NULL DEFAULT '',
  offer_id text NOT NULL DEFAULT '',
  workflow_id uuid REFERENCES tenant_workflows(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  CHECK (char_length(business_name) <= 80),
  CHECK (char_length(city) <= 80),
  CHECK (char_length(trade) <= 40),
  CHECK (char_length(offer_id) <= 40)
);
CREATE INDEX client_onboarding_tenant ON client_onboarding (tenant_id);
CREATE TRIGGER client_onboarding_updated BEFORE UPDATE ON client_onboarding
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();
"""

_BACKFILL = """
INSERT INTO client_onboarding (tenant_id, status)
SELECT id, 'skipped' FROM tenants WHERE deleted_at IS NULL
ON CONFLICT (tenant_id) DO NOTHING
"""
