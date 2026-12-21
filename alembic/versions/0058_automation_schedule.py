"""Per-company automation schedule, reminder offsets, send window, and sent-reminder log

Revision ID: 0058_automation_schedule
Revises: 0057_self_signup_modules
"""

from alembic import op

revision = "0058_automation_schedule"
down_revision = "0057_self_signup_modules"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(_UPGRADE)


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS automation_tenants()")
    op.execute("DROP TABLE IF EXISTS appointment_reminders")
    op.execute("DROP TABLE IF EXISTS tenant_automation_settings")


_UPGRADE = """
CREATE TABLE tenant_automation_settings (
  tenant_id uuid PRIMARY KEY REFERENCES tenants(id),
  timezone text NOT NULL DEFAULT 'America/Los_Angeles',
  morning_briefing_hour smallint NOT NULL DEFAULT 6 CHECK (morning_briefing_hour BETWEEN 0 AND 23),
  evening_briefing_hour smallint NOT NULL DEFAULT 17 CHECK (evening_briefing_hour BETWEEN 0 AND 23),
  briefings_enabled boolean NOT NULL DEFAULT true,
  appointment_reminders_enabled boolean NOT NULL DEFAULT true,
  appointment_reminder_offsets_hours integer[] NOT NULL DEFAULT ARRAY[24, 2],
  send_window_start_hour smallint NOT NULL DEFAULT 9 CHECK (send_window_start_hour BETWEEN 0 AND 23),
  send_window_end_hour smallint NOT NULL DEFAULT 19 CHECK (send_window_end_hour BETWEEN 0 AND 23),
  updated_at timestamptz NOT NULL DEFAULT now(),
  CHECK (morning_briefing_hour < evening_briefing_hour),
  CHECK (send_window_start_hour < send_window_end_hour),
  CHECK (cardinality(appointment_reminder_offsets_hours) BETWEEN 1 AND 4)
);
CREATE TRIGGER tenant_automation_settings_updated BEFORE UPDATE ON tenant_automation_settings
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();
ALTER TABLE tenant_automation_settings ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant_automation_settings FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON tenant_automation_settings
  USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant());
GRANT SELECT, INSERT, UPDATE ON tenant_automation_settings TO northcrest_app;
GRANT SELECT, INSERT, UPDATE ON tenant_automation_settings TO northcrest_worker;

INSERT INTO tenant_automation_settings (tenant_id, timezone)
SELECT id, timezone FROM tenants WHERE deleted_at IS NULL
ON CONFLICT (tenant_id) DO NOTHING;

CREATE TABLE appointment_reminders (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  appointment_id uuid NOT NULL REFERENCES appointments(id),
  offset_hours integer NOT NULL CHECK (offset_hours > 0),
  phone text NOT NULL,
  body text NOT NULL,
  status text NOT NULL CHECK (status IN ('sent', 'failed')),
  provider text NOT NULL DEFAULT '',
  provider_id text NOT NULL DEFAULT '',
  error text NOT NULL DEFAULT '',
  sent_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, appointment_id, offset_hours)
);
CREATE INDEX appointment_reminders_tenant ON appointment_reminders (tenant_id, created_at DESC);
ALTER TABLE appointment_reminders ENABLE ROW LEVEL SECURITY;
ALTER TABLE appointment_reminders FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON appointment_reminders
  USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant());
GRANT SELECT, INSERT, UPDATE ON appointment_reminders TO northcrest_app;
GRANT SELECT, INSERT, UPDATE ON appointment_reminders TO northcrest_worker;

CREATE OR REPLACE FUNCTION automation_tenants() RETURNS TABLE (tenant_id uuid)
LANGUAGE sql SECURITY DEFINER SET search_path = public AS
$$ SELECT id FROM tenants WHERE deleted_at IS NULL $$;
REVOKE ALL ON FUNCTION automation_tenants() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION automation_tenants() TO northcrest_worker;
"""
