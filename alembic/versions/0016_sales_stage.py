"""Sales stage on leads, and a quote's link back to its lead."""

from alembic import op

revision = "0016_sales_stage"
down_revision = "0015_personal_assistant_agent"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(_UP)


def downgrade() -> None:
    op.execute(_DOWN)


_UP = """
ALTER TABLE leads ADD COLUMN stage text NOT NULL DEFAULT 'new';
ALTER TABLE leads ADD CONSTRAINT leads_stage_known
  CHECK (stage IN ('new', 'contacted', 'quoted', 'won', 'lost'));
ALTER TABLE leads ADD COLUMN lost_reason text NOT NULL DEFAULT '';
ALTER TABLE leads ADD COLUMN contacted_at timestamptz;
ALTER TABLE leads ADD COLUMN quoted_at timestamptz;
ALTER TABLE leads ADD COLUMN closed_at timestamptz;
CREATE INDEX leads_stage_live ON leads (tenant_id, stage, created_at DESC) WHERE deleted_at IS NULL;

ALTER TABLE quotes ADD COLUMN lead_id uuid REFERENCES leads(id);
CREATE INDEX quotes_lead_live ON quotes (tenant_id, lead_id)
  WHERE lead_id IS NOT NULL AND deleted_at IS NULL;
"""

_DOWN = """
DROP INDEX IF EXISTS quotes_lead_live;
ALTER TABLE quotes DROP COLUMN IF EXISTS lead_id;
DROP INDEX IF EXISTS leads_stage_live;
ALTER TABLE leads DROP CONSTRAINT IF EXISTS leads_stage_known;
ALTER TABLE leads DROP COLUMN IF EXISTS closed_at;
ALTER TABLE leads DROP COLUMN IF EXISTS quoted_at;
ALTER TABLE leads DROP COLUMN IF EXISTS contacted_at;
ALTER TABLE leads DROP COLUMN IF EXISTS lost_reason;
ALTER TABLE leads DROP COLUMN IF EXISTS stage;
"""
