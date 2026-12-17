"""briefings: the morning and end-of-day summaries, one per company per day

Revision ID: 0026_briefings
Revises: 0025_vendors
"""

from alembic import op

revision = "0026_briefings"
down_revision = "0025_vendors"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
CREATE TABLE briefings (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  kind text NOT NULL CHECK (kind IN ('morning', 'evening')),
  for_date date NOT NULL,
  body text NOT NULL,
  recommendations jsonb NOT NULL DEFAULT '[]'::jsonb,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, kind, for_date)
);
ALTER TABLE briefings ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation ON briefings;
CREATE POLICY tenant_isolation ON briefings USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant());
GRANT SELECT, INSERT ON briefings TO northcrest_app;
GRANT SELECT, INSERT ON briefings TO northcrest_worker;

-- The worker cannot read other companies under row security, so it asks for the list through this one function.
CREATE OR REPLACE FUNCTION briefing_tenants() RETURNS TABLE (tenant_id uuid, timezone text)
LANGUAGE sql SECURITY DEFINER SET search_path = public AS
$$ SELECT id, timezone FROM tenants WHERE deleted_at IS NULL $$;
REVOKE ALL ON FUNCTION briefing_tenants() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION briefing_tenants() TO northcrest_worker;
"""
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS briefing_tenants()")
    op.execute("DROP TABLE IF EXISTS briefings")
