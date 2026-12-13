"""Versioned policy, verdicts, quarantine, and the worker claim function. Tenant isolation matches 0002."""

from alembic import op

revision = "0006_governance"
down_revision = "0005_dispatch_calendar"
branch_labels = None
depends_on = None

_TABLES = (
    "policy_versions",
    "policy_documents",
    "agent_runs",
    "policy_decisions",
    "governed_actions",
    "verifier_verdicts",
    "violations",
    "banned_terms",
    "lessons",
    "eval_cases",
    "tenant_controls",
    "agent_controls",
    "usage_charges",
    "owner_alerts",
    "quarantine_items",
)


def upgrade() -> None:
    op.execute(_CREATE)
    for table in _TABLES:
        _isolate(table)
    op.execute(_FUNCTION)
    op.execute(_ROLE)


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS claim_pending_outbox(integer)")
    for table in reversed(_TABLES):
        op.execute(f"DROP TABLE IF EXISTS {table}")
    op.execute(_RESTORE_BYPASS)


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
CREATE TABLE policy_versions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  version integer NOT NULL,
  reason text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz,
  UNIQUE (tenant_id, version)
);

CREATE TABLE policy_documents (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  version_id uuid NOT NULL REFERENCES policy_versions(id),
  kind text NOT NULL,
  agent_key text NOT NULL DEFAULT '',
  title text NOT NULL,
  body text NOT NULL,
  priority integer NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX policy_documents_version ON policy_documents (tenant_id, version_id);

CREATE TABLE agent_runs (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  agent_key text NOT NULL,
  policy_version integer NOT NULL,
  status text NOT NULL,
  block_reason text NOT NULL DEFAULT '',
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX agent_runs_tenant ON agent_runs (tenant_id, created_at DESC);

CREATE TABLE policy_decisions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  run_id uuid,
  agent_key text NOT NULL,
  action_kind text NOT NULL,
  outcome text NOT NULL,
  reason text NOT NULL,
  citation text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX policy_decisions_run ON policy_decisions (tenant_id, run_id);

CREATE TABLE governed_actions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  run_id uuid,
  agent_key text NOT NULL,
  action_kind text NOT NULL,
  subject_id text NOT NULL DEFAULT '',
  status text NOT NULL,
  compensating_kind text NOT NULL DEFAULT '',
  policy_version integer NOT NULL DEFAULT 0,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);

CREATE TABLE verifier_verdicts (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  run_id uuid,
  agent_key text NOT NULL,
  action_kind text NOT NULL,
  verdict text NOT NULL,
  reasons text NOT NULL,
  attempt integer NOT NULL DEFAULT 0,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX verifier_verdicts_run ON verifier_verdicts (tenant_id, run_id, created_at DESC);

CREATE TABLE violations (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  reporter_agent text NOT NULL,
  subject_agent text NOT NULL,
  action_id text NOT NULL DEFAULT '',
  summary text NOT NULL,
  status text NOT NULL DEFAULT 'open',
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);

CREATE TABLE banned_terms (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  term text NOT NULL,
  status text NOT NULL,
  proposed_by text NOT NULL,
  decided_by text NOT NULL DEFAULT '',
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX banned_terms_status ON banned_terms (tenant_id, status) WHERE deleted_at IS NULL;

CREATE TABLE lessons (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  source text NOT NULL,
  summary text NOT NULL,
  proposed_rule text NOT NULL,
  status text NOT NULL,
  proposed_by text NOT NULL,
  decided_by text NOT NULL DEFAULT '',
  policy_version integer NOT NULL DEFAULT 0,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);

CREATE TABLE eval_cases (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  lesson_id uuid NOT NULL REFERENCES lessons(id),
  title text NOT NULL,
  input_text text NOT NULL,
  expected text NOT NULL,
  status text NOT NULL DEFAULT 'active',
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);

CREATE TABLE tenant_controls (
  tenant_id uuid PRIMARY KEY REFERENCES tenants(id),
  killed boolean NOT NULL DEFAULT false,
  kill_reason text NOT NULL DEFAULT '',
  monthly_cost_cap numeric(14, 4) NOT NULL DEFAULT 100,
  input_rate_per_million numeric(14, 4) NOT NULL DEFAULT 0,
  output_rate_per_million numeric(14, 4) NOT NULL DEFAULT 0,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);

CREATE TABLE agent_controls (
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  agent_key text NOT NULL,
  killed boolean NOT NULL DEFAULT false,
  kill_reason text NOT NULL DEFAULT '',
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz,
  PRIMARY KEY (tenant_id, agent_key)
);

CREATE TABLE usage_charges (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  agent_key text NOT NULL,
  run_id uuid,
  cost_amount numeric(14, 4) NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX usage_charges_month ON usage_charges (tenant_id, created_at DESC);

CREATE TABLE owner_alerts (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  kind text NOT NULL,
  summary text NOT NULL,
  subject_id text NOT NULL DEFAULT '',
  status text NOT NULL DEFAULT 'open',
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);

CREATE TABLE quarantine_items (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  source text NOT NULL,
  threat_class text NOT NULL,
  excerpt text NOT NULL,
  status text NOT NULL DEFAULT 'held',
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX quarantine_status ON quarantine_items (tenant_id, status) WHERE deleted_at IS NULL;
"""

_FUNCTION = """
CREATE OR REPLACE FUNCTION claim_pending_outbox(p_limit integer)
RETURNS TABLE (id uuid, tenant_id uuid)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
BEGIN
  RETURN QUERY
  SELECT outbox.id, outbox.tenant_id
  FROM outbox
  WHERE status = 'pending' AND available_at <= now() AND deleted_at IS NULL
  ORDER BY available_at
  FOR UPDATE SKIP LOCKED
  LIMIT GREATEST(p_limit, 0);
END;
$$;
REVOKE ALL ON FUNCTION claim_pending_outbox(integer) FROM PUBLIC;
"""

_ROLE = """
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'northcrest_worker') THEN
    ALTER ROLE northcrest_worker NOBYPASSRLS;
    GRANT EXECUTE ON FUNCTION claim_pending_outbox(integer) TO northcrest_worker;
  END IF;
END $$;
"""

_RESTORE_BYPASS = """
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'northcrest_worker') THEN
    ALTER ROLE northcrest_worker BYPASSRLS;
  END IF;
END $$;
"""
