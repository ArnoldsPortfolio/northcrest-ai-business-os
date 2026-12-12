"""Keep row-level security on tenant_id so a soft delete can be stored."""

from alembic import op

revision = "0002_rls_allows_soft_delete"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

_TABLES = (
    "users",
    "phone_numbers",
    "channel_keys",
    "service_areas",
    "catalog_items",
    "technicians",
    "contacts",
    "leads",
    "conversations",
    "messages",
    "appointments",
    "jobs",
    "quotes",
    "quote_lines",
    "invoices",
    "payments",
    "reviews",
    "consent_records",
    "escalation_tasks",
    "outbox",
    "scheduled_work",
    "events",
    "audit_log",
    "agent_activity",
    "agent_metrics",
    "metric_samples",
    "tenant_rate_windows",
    "checkpoints",
)


def upgrade() -> None:
    op.execute("DROP POLICY IF EXISTS contacts_select ON contacts")
    op.execute("DROP POLICY IF EXISTS contacts_insert ON contacts")
    op.execute("DROP POLICY IF EXISTS contacts_update ON contacts")
    op.execute("DROP POLICY IF EXISTS contacts_delete ON contacts")
    for table in _TABLES:
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} "
            "USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant())"
        )


def downgrade() -> None:
    for table in _TABLES:
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} "
            "USING (tenant_id = app_tenant() AND deleted_at IS NULL) "
            "WITH CHECK (tenant_id = app_tenant())"
        )
