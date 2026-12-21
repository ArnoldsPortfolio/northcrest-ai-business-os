"""Platform observability events: API errors and worker run records, with forced RLS.

Revision ID: 0061_observability_logs
Revises: 0060_team_channels
"""

from alembic import op

revision = "0061_observability_logs"
down_revision = "0060_team_channels"
branch_labels = None
depends_on = None

_READ_TABLES = (
    "model_usage",
    "pilot_outbound_usage",
    "sms_messages",
    "appointment_reminders",
    "product_feedback",
)


def upgrade() -> None:
    op.execute(_UPGRADE)
    for table in _READ_TABLES:
        op.execute(f"GRANT SELECT ON {table} TO northcrest_platform")
        op.execute(f"DROP POLICY IF EXISTS platform_read ON {table}")
        op.execute(f"CREATE POLICY platform_read ON {table} FOR SELECT TO northcrest_platform USING (true)")


def downgrade() -> None:
    for table in _READ_TABLES:
        op.execute(f"DROP POLICY IF EXISTS platform_read ON {table}")
        op.execute(f"REVOKE SELECT ON {table} FROM northcrest_platform")
    op.execute("DROP FUNCTION IF EXISTS prune_observability_events(integer)")
    op.execute("DROP TABLE IF EXISTS observability_events")


_UPGRADE = """
CREATE TABLE observability_events (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  category text NOT NULL CHECK (category IN ('api', 'worker', 'scheduler', 'webhook')),
  level text NOT NULL CHECK (level IN ('info', 'warning', 'error')),
  service text NOT NULL DEFAULT '',
  source text NOT NULL DEFAULT '',
  message text NOT NULL DEFAULT '',
  status_code integer,
  duration_ms integer,
  status text NOT NULL DEFAULT '',
  summary jsonb NOT NULL DEFAULT '{}'::jsonb,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX observability_events_recent ON observability_events (created_at DESC);
CREATE INDEX observability_events_filter ON observability_events (level, category, created_at DESC);
ALTER TABLE observability_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE observability_events FORCE ROW LEVEL SECURITY;
CREATE POLICY platform_all ON observability_events
  FOR ALL TO northcrest_platform
  USING (true) WITH CHECK (true);
CREATE POLICY app_insert ON observability_events
  FOR INSERT TO northcrest_app
  WITH CHECK (true);
CREATE POLICY worker_insert ON observability_events
  FOR INSERT TO northcrest_worker
  WITH CHECK (true);
GRANT INSERT ON observability_events TO northcrest_app;
GRANT INSERT ON observability_events TO northcrest_worker;
GRANT SELECT, INSERT, DELETE ON observability_events TO northcrest_platform;

CREATE FUNCTION prune_observability_events(p_days integer) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE
  removed integer;
  keep integer := GREATEST(14, LEAST(30, COALESCE(p_days, 21)));
BEGIN
  DELETE FROM observability_events WHERE created_at < now() - make_interval(days => keep);
  GET DIAGNOSTICS removed = ROW_COUNT;
  RETURN removed;
END
$$;
REVOKE ALL ON FUNCTION prune_observability_events(integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION prune_observability_events(integer) TO northcrest_app;
GRANT EXECUTE ON FUNCTION prune_observability_events(integer) TO northcrest_worker;
GRANT EXECUTE ON FUNCTION prune_observability_events(integer) TO northcrest_platform;
"""
