"""Register the Personal Assistant for every company. Safe to run again."""

from alembic import op

revision = "0015_personal_assistant_agent"
down_revision = "0014_embedding_dimensions"
branch_labels = None
depends_on = None

_BACKFILL = """
INSERT INTO agent_metrics (tenant_id, agent_key, display_name, sector, status)
SELECT t.id, 'personal-assistant', 'Personal Assistant Agent', 'Desk', 'healthy'
FROM tenants t
WHERE t.deleted_at IS NULL
  AND NOT EXISTS (
    SELECT 1 FROM agent_metrics m
    WHERE m.tenant_id = t.id
      AND m.agent_key = 'personal-assistant'
      AND m.deleted_at IS NULL
  );
"""

_TRIGGER = """
CREATE OR REPLACE FUNCTION register_personal_assistant()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
  INSERT INTO agent_metrics (tenant_id, agent_key, display_name, sector, status)
  SELECT NEW.id, 'personal-assistant', 'Personal Assistant Agent', 'Desk', 'healthy'
  WHERE NOT EXISTS (
    SELECT 1 FROM agent_metrics
    WHERE tenant_id = NEW.id
      AND agent_key = 'personal-assistant'
      AND deleted_at IS NULL
  );
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS tenants_personal_assistant ON tenants;
CREATE TRIGGER tenants_personal_assistant
  AFTER INSERT ON tenants
  FOR EACH ROW EXECUTE FUNCTION register_personal_assistant();
"""


def upgrade() -> None:
    op.execute(_BACKFILL)
    op.execute(_TRIGGER)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS tenants_personal_assistant ON tenants")
    op.execute("DROP FUNCTION IF EXISTS register_personal_assistant()")
