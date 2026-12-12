"""Personal Assistant Agent tables. Tenant isolation matches revision 0002."""

from alembic import op

revision = "0003_main_assistant"
down_revision = "0002_rls_allows_soft_delete"
branch_labels = None
depends_on = None

_TABLES = (
    "assistant_threads",
    "assistant_messages",
    "assistant_memories",
    "assistant_suggestions",
)

_MESSAGE_PARTITIONS = (
    "assistant_messages_2026_12",
    "assistant_messages_2027_01",
    "assistant_messages_default",
)


def upgrade() -> None:
    op.execute(_CREATE)
    for table in _TABLES:
        _isolate(table)
    for table in _MESSAGE_PARTITIONS:
        _isolate_partition(table)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS assistant_messages")
    op.execute("DROP SEQUENCE IF EXISTS assistant_message_ordinal")
    op.execute("DROP TABLE IF EXISTS assistant_suggestions")
    op.execute("DROP TABLE IF EXISTS assistant_memories")
    op.execute("DROP TABLE IF EXISTS assistant_threads")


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


def _isolate_partition(table: str) -> None:
    """Direct reads of a partition must not skip the parent policy."""
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO northcrest_app")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO northcrest_worker")


_CREATE = """
CREATE TABLE assistant_threads (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  owner_user_id uuid NOT NULL REFERENCES users(id),
  title text NOT NULL DEFAULT '',
  channel text NOT NULL DEFAULT 'text' CHECK (channel IN ('text', 'voice')),
  summary text NOT NULL DEFAULT '',
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX assistant_threads_owner ON assistant_threads (tenant_id, owner_user_id, updated_at DESC)
  WHERE deleted_at IS NULL;
CREATE TRIGGER assistant_threads_updated BEFORE UPDATE ON assistant_threads
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE SEQUENCE assistant_message_ordinal;

CREATE TABLE assistant_messages (
  id uuid NOT NULL DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL,
  thread_id uuid NOT NULL REFERENCES assistant_threads(id),
  ordinal bigint NOT NULL DEFAULT nextval('assistant_message_ordinal'),
  role text NOT NULL CHECK (role IN ('owner', 'assistant', 'tool')),
  modality text NOT NULL DEFAULT 'text' CHECK (modality IN ('text', 'voice')),
  body text NOT NULL,
  tool_name text,
  model text,
  input_tokens integer NOT NULL DEFAULT 0,
  output_tokens integer NOT NULL DEFAULT 0,
  cost_amount numeric(14, 4) NOT NULL DEFAULT 0,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz,
  PRIMARY KEY (id, created_at)
) PARTITION BY RANGE (created_at);
CREATE TABLE assistant_messages_2026_12 PARTITION OF assistant_messages
  FOR VALUES FROM ('2026-12-01') TO ('2027-01-01');
CREATE TABLE assistant_messages_2027_01 PARTITION OF assistant_messages
  FOR VALUES FROM ('2027-01-01') TO ('2027-02-01');
CREATE TABLE assistant_messages_default PARTITION OF assistant_messages DEFAULT;
ALTER SEQUENCE assistant_message_ordinal OWNED BY assistant_messages.ordinal;
GRANT USAGE, SELECT ON SEQUENCE assistant_message_ordinal TO northcrest_app, northcrest_worker;
CREATE INDEX assistant_messages_thread ON assistant_messages (tenant_id, thread_id, ordinal);
CREATE TRIGGER assistant_messages_updated BEFORE UPDATE ON assistant_messages
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TABLE assistant_memories (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  owner_user_id uuid REFERENCES users(id),
  kind text NOT NULL CHECK (kind IN ('preference', 'decision', 'correction', 'fact')),
  subject text NOT NULL,
  content text NOT NULL,
  source text NOT NULL CHECK (source IN ('owner_stated', 'owner_confirmed', 'inferred', 'suggestion_feedback')),
  status text NOT NULL DEFAULT 'proposed' CHECK (status IN ('proposed', 'active', 'superseded', 'rejected')),
  confidence numeric(4, 3) NOT NULL DEFAULT 0.500,
  evidence_message_id uuid,
  supersedes_id uuid REFERENCES assistant_memories(id),
  last_used_at timestamptz,
  use_count integer NOT NULL DEFAULT 0,
  search_vector tsvector GENERATED ALWAYS AS (
    to_tsvector('english', coalesce(subject, '') || ' ' || coalesce(content, ''))
  ) STORED,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX assistant_memories_active ON assistant_memories (tenant_id, status, kind) WHERE deleted_at IS NULL;
CREATE INDEX assistant_memories_search ON assistant_memories USING gin (search_vector);
CREATE TRIGGER assistant_memories_updated BEFORE UPDATE ON assistant_memories
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TABLE assistant_suggestions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  trigger_event_id uuid,
  trigger_kind text NOT NULL,
  thread_id uuid,
  rule_key text NOT NULL,
  title text NOT NULL,
  reason text NOT NULL,
  action_kind text NOT NULL,
  action_ref jsonb NOT NULL DEFAULT '{}'::jsonb,
  gate_kind text NOT NULL CHECK (gate_kind IN ('none', 'owner_confirm', 'human_interrupt')),
  required_role text NOT NULL DEFAULT 'owner',
  priority integer NOT NULL DEFAULT 3,
  money_impact_amount numeric(14, 2),
  score numeric(6, 3) NOT NULL DEFAULT 0,
  status text NOT NULL DEFAULT 'proposed'
    CHECK (status IN ('proposed', 'approved', 'rejected', 'expired', 'superseded', 'done')),
  decided_by_user_id uuid,
  decided_at timestamptz,
  reject_reason text,
  gate_ref text,
  held_until timestamptz,
  expires_at timestamptz,
  dedupe_key text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE UNIQUE INDEX assistant_suggestions_dedupe_live ON assistant_suggestions (tenant_id, dedupe_key)
  WHERE deleted_at IS NULL AND status = 'proposed';
CREATE INDEX assistant_suggestions_open ON assistant_suggestions (tenant_id, status, score DESC)
  WHERE deleted_at IS NULL;
CREATE TRIGGER assistant_suggestions_updated BEFORE UPDATE ON assistant_suggestions
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();
"""
