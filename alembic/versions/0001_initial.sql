-- Initial system of record. Applied only by Alembic revision 0001.
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS btree_gist;

CREATE OR REPLACE FUNCTION app_tenant() RETURNS uuid
LANGUAGE sql STABLE AS $$
  SELECT NULLIF(current_setting('app.tenant_id', true), '')::uuid
$$;

CREATE OR REPLACE FUNCTION set_updated_at() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  NEW.updated_at = now();
  RETURN NEW;
END;
$$;

CREATE TABLE tenants (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  slug text NOT NULL,
  name text NOT NULL,
  timezone text NOT NULL DEFAULT 'America/Los_Angeles',
  vertical text NOT NULL DEFAULT 'home_services',
  config jsonb NOT NULL DEFAULT '{}'::jsonb,
  go_live boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE UNIQUE INDEX tenants_slug_live ON tenants (slug) WHERE deleted_at IS NULL;
CREATE TRIGGER tenants_updated BEFORE UPDATE ON tenants
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TABLE users (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  email text NOT NULL,
  full_name text NOT NULL,
  role text NOT NULL CHECK (role IN ('owner', 'dispatcher', 'technician', 'platform_admin')),
  password_hash text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE UNIQUE INDEX users_tenant_email_live ON users (tenant_id, lower(email)) WHERE deleted_at IS NULL;
CREATE INDEX users_tenant_created ON users (tenant_id, created_at DESC);
CREATE TRIGGER users_updated BEFORE UPDATE ON users
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TABLE phone_numbers (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  e164 text NOT NULL,
  purpose text NOT NULL DEFAULT 'main',
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE UNIQUE INDEX phone_numbers_e164_live ON phone_numbers (e164) WHERE deleted_at IS NULL;
CREATE INDEX phone_numbers_tenant ON phone_numbers (tenant_id) WHERE deleted_at IS NULL;

CREATE TABLE channel_keys (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  key_id text NOT NULL,
  secret text NOT NULL,
  kind text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE UNIQUE INDEX channel_keys_key_live ON channel_keys (key_id) WHERE deleted_at IS NULL;
CREATE INDEX channel_keys_tenant ON channel_keys (tenant_id);

CREATE TABLE service_areas (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  postal_code text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE UNIQUE INDEX service_areas_live ON service_areas (tenant_id, postal_code) WHERE deleted_at IS NULL;

CREATE TABLE catalog_items (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  sku text NOT NULL,
  name text NOT NULL,
  unit_price numeric(14, 2) NOT NULL,
  unit_cost numeric(14, 2) NOT NULL,
  qty_min integer NOT NULL DEFAULT 1,
  qty_max integer NOT NULL DEFAULT 20,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz,
  search_vector tsvector GENERATED ALWAYS AS (
    to_tsvector('english', coalesce(sku, '') || ' ' || coalesce(name, ''))
  ) STORED
);
CREATE UNIQUE INDEX catalog_sku_live ON catalog_items (tenant_id, sku) WHERE deleted_at IS NULL;
CREATE INDEX catalog_search ON catalog_items USING gin (search_vector);

CREATE TABLE technicians (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  full_name text NOT NULL,
  skills text[] NOT NULL DEFAULT '{}',
  active boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX technicians_tenant_active ON technicians (tenant_id, active) WHERE deleted_at IS NULL;

CREATE TABLE contacts (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  full_name text NOT NULL,
  phone text,
  email text,
  external_id text,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz,
  search_vector tsvector GENERATED ALWAYS AS (
    to_tsvector('english', coalesce(full_name, '') || ' ' || coalesce(email, '') || ' ' || coalesce(phone, ''))
  ) STORED
);
CREATE INDEX contacts_tenant_phone ON contacts (tenant_id, phone) WHERE deleted_at IS NULL;
CREATE UNIQUE INDEX contacts_external_live ON contacts (tenant_id, external_id) WHERE external_id IS NOT NULL AND deleted_at IS NULL;
CREATE INDEX contacts_search ON contacts USING gin (search_vector);
CREATE INDEX contacts_tenant_created ON contacts (tenant_id, created_at DESC);
CREATE TRIGGER contacts_updated BEFORE UPDATE ON contacts
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TABLE leads (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  contact_id uuid,
  source text NOT NULL,
  campaign text NOT NULL DEFAULT '',
  status text NOT NULL,
  score integer,
  tier text,
  score_reasons text[] NOT NULL DEFAULT '{}',
  urgency text NOT NULL DEFAULT 'routine',
  external_id text,
  problem text NOT NULL DEFAULT '',
  postal_code text NOT NULL DEFAULT '',
  budget_amount numeric(14, 2),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz,
  search_vector tsvector GENERATED ALWAYS AS (
    to_tsvector('english', coalesce(problem, '') || ' ' || coalesce(source, '') || ' ' || coalesce(campaign, ''))
  ) STORED
);
CREATE INDEX leads_tenant_status ON leads (tenant_id, status, created_at DESC) WHERE deleted_at IS NULL;
CREATE UNIQUE INDEX leads_external_live ON leads (tenant_id, external_id) WHERE external_id IS NOT NULL AND deleted_at IS NULL;
CREATE INDEX leads_search ON leads USING gin (search_vector);
CREATE TRIGGER leads_updated BEFORE UPDATE ON leads
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TABLE conversations (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  contact_id uuid,
  channel text NOT NULL,
  workflow_status text NOT NULL DEFAULT 'open',
  active_flow text,
  handoff_state text NOT NULL DEFAULT 'ai',
  state jsonb NOT NULL DEFAULT '{}'::jsonb,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX conversations_tenant_updated ON conversations (tenant_id, updated_at DESC) WHERE deleted_at IS NULL;
CREATE TRIGGER conversations_updated BEFORE UPDATE ON conversations
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- Large append-mostly tables are partitioned by month. Primary keys include created_at.
CREATE TABLE messages (
  id uuid NOT NULL DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL,
  conversation_id uuid,
  direction text NOT NULL,
  channel text NOT NULL,
  body text NOT NULL,
  blocked boolean NOT NULL DEFAULT false,
  block_reason text,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz,
  search_vector tsvector GENERATED ALWAYS AS (to_tsvector('english', coalesce(body, ''))) STORED,
  PRIMARY KEY (id, created_at)
) PARTITION BY RANGE (created_at);

CREATE TABLE messages_2026_12 PARTITION OF messages
  FOR VALUES FROM ('2026-12-01') TO ('2027-01-01');
CREATE TABLE messages_2027_01 PARTITION OF messages
  FOR VALUES FROM ('2027-01-01') TO ('2027-02-01');
CREATE TABLE messages_default PARTITION OF messages DEFAULT;
CREATE INDEX messages_tenant_created ON messages (tenant_id, created_at DESC);
CREATE INDEX messages_search ON messages USING gin (search_vector);

CREATE TABLE events (
  id uuid NOT NULL DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL,
  name text NOT NULL,
  payload jsonb NOT NULL DEFAULT '{}'::jsonb,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz,
  PRIMARY KEY (id, created_at)
) PARTITION BY RANGE (created_at);
CREATE TABLE events_2026_12 PARTITION OF events
  FOR VALUES FROM ('2026-12-01') TO ('2027-01-01');
CREATE TABLE events_2027_01 PARTITION OF events
  FOR VALUES FROM ('2027-01-01') TO ('2027-02-01');
CREATE TABLE events_default PARTITION OF events DEFAULT;
CREATE INDEX events_tenant_time ON events (tenant_id, created_at DESC);

CREATE TABLE metric_samples (
  id uuid NOT NULL DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL,
  agent_key text NOT NULL,
  latency_ms integer NOT NULL,
  cost_amount numeric(14, 4) NOT NULL DEFAULT 0,
  tokens integer NOT NULL DEFAULT 0,
  success boolean NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz,
  PRIMARY KEY (id, created_at)
) PARTITION BY RANGE (created_at);
CREATE TABLE metric_samples_2026_12 PARTITION OF metric_samples
  FOR VALUES FROM ('2026-12-01') TO ('2027-01-01');
CREATE TABLE metric_samples_2027_01 PARTITION OF metric_samples
  FOR VALUES FROM ('2027-01-01') TO ('2027-02-01');
CREATE TABLE metric_samples_default PARTITION OF metric_samples DEFAULT;
CREATE INDEX metric_samples_tenant_agent ON metric_samples (tenant_id, agent_key, created_at DESC);

CREATE TABLE appointments (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  contact_id uuid,
  technician_id uuid NOT NULL,
  starts_at timestamptz NOT NULL,
  ends_at timestamptz NOT NULL,
  status text NOT NULL CHECK (status IN ('held', 'booked', 'in_progress', 'done', 'cancelled', 'no_show')),
  title text NOT NULL DEFAULT '',
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX appointments_tenant_start ON appointments (tenant_id, starts_at) WHERE deleted_at IS NULL;
ALTER TABLE appointments ADD CONSTRAINT appointments_no_overlap
  EXCLUDE USING gist (
    tenant_id WITH =,
    technician_id WITH =,
    tstzrange(starts_at, ends_at, '[)') WITH &&
  ) WHERE (status IN ('held', 'booked', 'in_progress') AND deleted_at IS NULL);

CREATE TABLE jobs (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  contact_id uuid,
  appointment_id uuid,
  technician_id uuid,
  title text NOT NULL,
  status text NOT NULL,
  priority text NOT NULL DEFAULT 'standard',
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz,
  search_vector tsvector GENERATED ALWAYS AS (to_tsvector('english', coalesce(title, ''))) STORED
);
CREATE INDEX jobs_tenant_status ON jobs (tenant_id, status, created_at DESC) WHERE deleted_at IS NULL;
CREATE INDEX jobs_search ON jobs USING gin (search_vector);
CREATE TRIGGER jobs_updated BEFORE UPDATE ON jobs
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TABLE quotes (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  contact_id uuid,
  title text NOT NULL,
  status text NOT NULL,
  total_amount numeric(14, 2) NOT NULL,
  margin_bps integer NOT NULL DEFAULT 0,
  needs_review boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz,
  search_vector tsvector GENERATED ALWAYS AS (to_tsvector('english', coalesce(title, ''))) STORED
);
CREATE INDEX quotes_tenant_status ON quotes (tenant_id, status, created_at DESC) WHERE deleted_at IS NULL;
CREATE INDEX quotes_search ON quotes USING gin (search_vector);
CREATE TRIGGER quotes_updated BEFORE UPDATE ON quotes
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TABLE quote_lines (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  quote_id uuid NOT NULL REFERENCES quotes(id),
  sku text NOT NULL,
  qty integer NOT NULL,
  unit_price numeric(14, 2) NOT NULL,
  unit_cost numeric(14, 2) NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);

CREATE TABLE invoices (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  contact_id uuid,
  job_id uuid,
  status text NOT NULL,
  total_amount numeric(14, 2) NOT NULL,
  balance_amount numeric(14, 2) NOT NULL,
  due_on date,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX invoices_tenant_status ON invoices (tenant_id, status, created_at DESC) WHERE deleted_at IS NULL;
CREATE TRIGGER invoices_updated BEFORE UPDATE ON invoices
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TABLE payments (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  invoice_id uuid,
  amount numeric(14, 2) NOT NULL,
  status text NOT NULL,
  provider_ref text,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX payments_tenant_created ON payments (tenant_id, created_at DESC) WHERE deleted_at IS NULL;

CREATE TABLE reviews (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  contact_id uuid,
  private_rating integer,
  public_url text,
  status text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX reviews_tenant_created ON reviews (tenant_id, created_at DESC) WHERE deleted_at IS NULL;

CREATE TABLE consent_records (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  phone text,
  channel text NOT NULL,
  granted boolean NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX consent_tenant_phone ON consent_records (tenant_id, phone, channel) WHERE deleted_at IS NULL;

CREATE TABLE escalation_tasks (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  reason text NOT NULL,
  priority integer NOT NULL DEFAULT 3,
  status text NOT NULL DEFAULT 'open',
  summary text NOT NULL DEFAULT '',
  due_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX escalations_tenant_status ON escalation_tasks (tenant_id, status, created_at DESC) WHERE deleted_at IS NULL;
CREATE TRIGGER escalations_updated BEFORE UPDATE ON escalation_tasks
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TABLE outbox (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  topic text NOT NULL,
  payload jsonb NOT NULL,
  idempotency_key text NOT NULL,
  status text NOT NULL DEFAULT 'pending',
  attempts integer NOT NULL DEFAULT 0,
  available_at timestamptz NOT NULL DEFAULT now(),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE UNIQUE INDEX outbox_idem_live ON outbox (tenant_id, idempotency_key) WHERE deleted_at IS NULL;
CREATE INDEX outbox_pending ON outbox (status, available_at) WHERE deleted_at IS NULL;

CREATE TABLE scheduled_work (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  kind text NOT NULL,
  run_at timestamptz NOT NULL,
  payload jsonb NOT NULL DEFAULT '{}'::jsonb,
  status text NOT NULL DEFAULT 'pending',
  idempotency_key text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE UNIQUE INDEX scheduled_idem_live ON scheduled_work (tenant_id, idempotency_key) WHERE deleted_at IS NULL;

CREATE TABLE audit_log (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  actor text NOT NULL,
  action text NOT NULL,
  subject_id text,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX audit_tenant_created ON audit_log (tenant_id, created_at DESC);

CREATE TABLE agent_activity (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  sector text NOT NULL,
  actor_kind text NOT NULL CHECK (actor_kind IN ('agent', 'engineer')),
  actor_name text NOT NULL,
  summary text NOT NULL,
  status text NOT NULL DEFAULT 'ok',
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX activity_tenant_sector ON agent_activity (tenant_id, sector, created_at DESC) WHERE deleted_at IS NULL;

CREATE TABLE agent_metrics (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  agent_key text NOT NULL,
  display_name text NOT NULL,
  sector text NOT NULL,
  status text NOT NULL,
  tasks_run integer NOT NULL DEFAULT 0,
  success_rate numeric(6, 2) NOT NULL DEFAULT 0,
  error_rate numeric(6, 2) NOT NULL DEFAULT 0,
  latency_ms integer NOT NULL DEFAULT 0,
  cost_amount numeric(14, 4) NOT NULL DEFAULT 0,
  tokens integer NOT NULL DEFAULT 0,
  handoffs integer NOT NULL DEFAULT 0,
  escalations integer NOT NULL DEFAULT 0,
  last_activity timestamptz NOT NULL DEFAULT now(),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE UNIQUE INDEX agent_metrics_key_live ON agent_metrics (tenant_id, agent_key) WHERE deleted_at IS NULL;

CREATE TABLE tenant_rate_windows (
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  bucket text NOT NULL,
  window_start timestamptz NOT NULL,
  hit_count integer NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz,
  PRIMARY KEY (tenant_id, bucket, window_start)
);

CREATE TABLE checkpoints (
  thread_id text PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  cursor jsonb NOT NULL DEFAULT '{}'::jsonb,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);

CREATE OR REPLACE FUNCTION app_authenticate(p_email text)
RETURNS TABLE (user_id uuid, tenant_id uuid, password_hash text, role text, full_name text)
LANGUAGE sql
SECURITY DEFINER
SET search_path = public
AS $$
  SELECT id, tenant_id, password_hash, role, full_name
  FROM users
  WHERE lower(email) = lower(p_email) AND deleted_at IS NULL
$$;
REVOKE ALL ON FUNCTION app_authenticate(text) FROM PUBLIC;

DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY[
    'users', 'phone_numbers', 'channel_keys', 'service_areas', 'catalog_items',
    'technicians', 'contacts', 'leads', 'conversations', 'messages', 'appointments',
    'jobs', 'quotes', 'quote_lines', 'invoices', 'payments', 'reviews',
    'consent_records', 'escalation_tasks', 'outbox', 'scheduled_work', 'events',
    'audit_log', 'agent_activity', 'agent_metrics', 'metric_samples',
    'tenant_rate_windows', 'checkpoints'
  ]
  LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format('DROP POLICY IF EXISTS tenant_isolation ON %I', t);
    EXECUTE format(
      'CREATE POLICY tenant_isolation ON %I USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant())',
      t
    );
    EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON %I TO northcrest_app', t);
    EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON %I TO northcrest_worker', t);
  END LOOP;
END $$;

ALTER TABLE tenants ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenants FORCE ROW LEVEL SECURITY;
CREATE POLICY read_own_tenant ON tenants
  FOR SELECT USING (id = app_tenant() AND deleted_at IS NULL);
CREATE POLICY update_own_tenant ON tenants
  FOR UPDATE USING (id = app_tenant() AND deleted_at IS NULL) WITH CHECK (id = app_tenant());
GRANT SELECT, UPDATE ON tenants TO northcrest_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO northcrest_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO northcrest_worker;
GRANT EXECUTE ON FUNCTION app_authenticate(text) TO northcrest_app;
GRANT EXECUTE ON FUNCTION app_tenant() TO northcrest_app, northcrest_worker;
