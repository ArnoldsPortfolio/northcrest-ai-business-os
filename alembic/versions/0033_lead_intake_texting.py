"""lead intake from outside sources (signed webhook, Meta lead ads) and two-way texting with consent

Revision ID: 0033_lead_intake_texting
Revises: 0032_finance_bank
"""

from alembic import op

revision = "0033_lead_intake_texting"
down_revision = "0032_finance_bank"
branch_labels = None
depends_on = None

_TABLES = ("lead_sources", "intake_events", "texting_settings", "sms_automations", "sms_messages")


def upgrade() -> None:
    op.execute(
        """
CREATE TABLE lead_sources (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  kind text NOT NULL CHECK (kind IN ('webhook', 'meta')),
  label text NOT NULL,
  key_hash text,
  key_hint text NOT NULL DEFAULT '',
  page_id text,
  active boolean NOT NULL DEFAULT true,
  last_received_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE UNIQUE INDEX lead_sources_key ON lead_sources (key_hash) WHERE key_hash IS NOT NULL AND deleted_at IS NULL;
CREATE UNIQUE INDEX lead_sources_page ON lead_sources (page_id) WHERE page_id IS NOT NULL AND deleted_at IS NULL;

CREATE TABLE intake_events (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  source_id uuid,
  kind text NOT NULL,
  outcome text NOT NULL CHECK (outcome IN ('created', 'duplicate', 'rejected')),
  reason text NOT NULL DEFAULT '',
  lead_id uuid,
  summary jsonb NOT NULL DEFAULT '{}'::jsonb,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX intake_events_tenant ON intake_events (tenant_id, created_at DESC);

CREATE TABLE texting_settings (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL UNIQUE REFERENCES tenants(id),
  from_number text NOT NULL DEFAULT '',
  quiet_start time NOT NULL DEFAULT '20:00',
  quiet_end time NOT NULL DEFAULT '08:00',
  business_name text NOT NULL DEFAULT '',
  help_reply text NOT NULL DEFAULT '',
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE sms_automations (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  key text NOT NULL,
  label text NOT NULL,
  body text NOT NULL,
  enabled boolean NOT NULL DEFAULT false,
  delay_minutes integer NOT NULL DEFAULT 0 CHECK (delay_minutes >= 0 AND delay_minutes <= 20160),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, key)
);

CREATE TABLE sms_messages (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  contact_id uuid,
  lead_id uuid,
  phone text NOT NULL,
  direction text NOT NULL CHECK (direction IN ('in', 'out')),
  body text NOT NULL,
  status text NOT NULL CHECK (status IN ('queued', 'sent', 'delivered', 'failed', 'received', 'blocked')),
  block_reason text NOT NULL DEFAULT '',
  provider text NOT NULL DEFAULT '',
  provider_id text NOT NULL DEFAULT '',
  error text NOT NULL DEFAULT '',
  automation_key text,
  send_after timestamptz NOT NULL DEFAULT now(),
  sent_at timestamptz,
  created_by uuid,
  read_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX sms_messages_thread ON sms_messages (tenant_id, phone, created_at DESC);
CREATE INDEX sms_messages_due ON sms_messages (status, send_after) WHERE status = 'queued';
CREATE INDEX sms_messages_provider ON sms_messages (provider_id) WHERE provider_id <> '';
CREATE UNIQUE INDEX sms_messages_once ON sms_messages (tenant_id, lead_id, automation_key) WHERE automation_key IS NOT NULL;

ALTER TABLE consent_records ADD COLUMN source text NOT NULL DEFAULT 'unknown';
ALTER TABLE consent_records ADD COLUMN evidence text NOT NULL DEFAULT '';

CREATE OR REPLACE FUNCTION app_resolve_lead_key(p_hash text)
RETURNS TABLE (source_id uuid, tenant_id uuid, kind text)
LANGUAGE sql SECURITY DEFINER SET search_path = public AS $$
  SELECT id, tenant_id, kind FROM lead_sources WHERE key_hash = p_hash AND active AND deleted_at IS NULL
$$;
CREATE OR REPLACE FUNCTION app_resolve_meta_page(p_page_id text)
RETURNS TABLE (source_id uuid, tenant_id uuid)
LANGUAGE sql SECURITY DEFINER SET search_path = public AS $$
  SELECT id, tenant_id FROM lead_sources WHERE kind = 'meta' AND page_id = p_page_id AND active AND deleted_at IS NULL
$$;
CREATE OR REPLACE FUNCTION app_resolve_sms_number(p_digits text)
RETURNS TABLE (tenant_id uuid)
LANGUAGE sql SECURITY DEFINER SET search_path = public AS $$
  SELECT tenant_id FROM texting_settings WHERE p_digits <> '' AND regexp_replace(from_number, '\\D', '', 'g') = p_digits
$$;
CREATE OR REPLACE FUNCTION app_resolve_sms_message(p_provider_id text)
RETURNS TABLE (tenant_id uuid)
LANGUAGE sql SECURITY DEFINER SET search_path = public AS $$
  SELECT tenant_id FROM sms_messages WHERE p_provider_id <> '' AND provider_id = p_provider_id LIMIT 1
$$;
REVOKE ALL ON FUNCTION app_resolve_lead_key(text), app_resolve_meta_page(text), app_resolve_sms_number(text), app_resolve_sms_message(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_resolve_lead_key(text), app_resolve_meta_page(text), app_resolve_sms_number(text), app_resolve_sms_message(text) TO northcrest_app;
"""
    )
    for table in _TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
        op.execute(f"CREATE POLICY tenant_isolation ON {table} USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant())")
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO northcrest_app")
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO northcrest_worker")


def downgrade() -> None:
    op.execute(
        "DROP FUNCTION IF EXISTS app_resolve_lead_key(text), app_resolve_meta_page(text), app_resolve_sms_number(text), app_resolve_sms_message(text)"
    )
    for table in reversed(_TABLES):
        op.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
    op.execute("ALTER TABLE consent_records DROP COLUMN IF EXISTS evidence, DROP COLUMN IF EXISTS source")
