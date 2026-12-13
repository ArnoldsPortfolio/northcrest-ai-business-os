"""Dispatch calendar: technician login link, team meetings, quarterly goals."""

from alembic import op

revision = "0005_dispatch_calendar"
down_revision = "0004_listen_preference"
branch_labels = None
depends_on = None

_TABLES = ("team_meetings", "quarterly_goals")


def upgrade() -> None:
    op.execute(_CREATE)
    for table in _TABLES:
        _isolate(table)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS quarterly_goals")
    op.execute("DROP TABLE IF EXISTS team_meetings")
    op.execute("ALTER TABLE technicians DROP COLUMN IF EXISTS user_id")


def _isolate(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
    op.execute(
        f"CREATE POLICY tenant_isolation ON {table} "
        "USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant())"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO northcrest_app")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO northcrest_worker")


_CREATE = """
ALTER TABLE technicians ADD COLUMN user_id uuid REFERENCES users(id);
CREATE UNIQUE INDEX technicians_user_live ON technicians (tenant_id, user_id)
  WHERE user_id IS NOT NULL AND deleted_at IS NULL;

UPDATE technicians AS t
SET user_id = u.id
FROM users AS u
WHERE t.user_id IS NULL
  AND t.deleted_at IS NULL
  AND u.deleted_at IS NULL
  AND u.tenant_id = t.tenant_id
  AND u.role = 'technician'
  AND lower(u.full_name) = lower(t.full_name);

CREATE TABLE team_meetings (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  title text NOT NULL CHECK (char_length(title) BETWEEN 1 AND 160),
  notes text NOT NULL DEFAULT '',
  location text NOT NULL DEFAULT '',
  starts_at timestamptz NOT NULL,
  ends_at timestamptz NOT NULL,
  created_by uuid REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz,
  CHECK (ends_at > starts_at),
  CHECK (char_length(notes) <= 4000),
  CHECK (char_length(location) <= 160)
);
CREATE INDEX team_meetings_tenant_start ON team_meetings (tenant_id, starts_at) WHERE deleted_at IS NULL;
CREATE TRIGGER team_meetings_updated BEFORE UPDATE ON team_meetings
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TABLE quarterly_goals (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  title text NOT NULL CHECK (char_length(title) BETWEEN 1 AND 160),
  detail text NOT NULL DEFAULT '',
  goal_year integer NOT NULL CHECK (goal_year BETWEEN 2000 AND 2100),
  quarter integer NOT NULL CHECK (quarter BETWEEN 1 AND 4),
  status text NOT NULL DEFAULT 'planned' CHECK (status IN ('planned', 'on_track', 'at_risk', 'done')),
  progress integer NOT NULL DEFAULT 0 CHECK (progress BETWEEN 0 AND 100),
  created_by uuid REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz,
  CHECK (char_length(detail) <= 4000)
);
CREATE INDEX quarterly_goals_tenant_period ON quarterly_goals (tenant_id, goal_year, quarter)
  WHERE deleted_at IS NULL;
CREATE TRIGGER quarterly_goals_updated BEFORE UPDATE ON quarterly_goals
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();
"""
