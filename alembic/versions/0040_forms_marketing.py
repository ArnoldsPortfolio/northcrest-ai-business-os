"""lead forms (public page that creates leads) and email marketing (subscribers, campaigns)

Revision ID: 0040_forms_marketing
Revises: 0039_more_connections
"""

from alembic import op

revision = "0040_forms_marketing"
down_revision = "0039_more_connections"
branch_labels = None
depends_on = None

_TABLES = ("lead_forms", "marketing_subscribers", "email_campaigns", "campaign_sends")


def upgrade() -> None:
    op.execute(
        """
CREATE TABLE lead_forms (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  name text NOT NULL CHECK (char_length(name) BETWEEN 1 AND 80),
  token text NOT NULL,
  title text NOT NULL DEFAULT '',
  intro text NOT NULL DEFAULT '',
  ask_phone boolean NOT NULL DEFAULT true,
  ask_message boolean NOT NULL DEFAULT true,
  offer_updates boolean NOT NULL DEFAULT false,
  source text NOT NULL DEFAULT 'web form',
  active boolean NOT NULL DEFAULT true,
  submissions integer NOT NULL DEFAULT 0,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE UNIQUE INDEX lead_forms_token ON lead_forms (token);

CREATE TABLE marketing_subscribers (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  email text NOT NULL,
  full_name text NOT NULL DEFAULT '',
  status text NOT NULL DEFAULT 'subscribed' CHECK (status IN ('subscribed', 'unsubscribed')),
  token text NOT NULL,
  source text NOT NULL DEFAULT 'added by owner',
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX marketing_subscribers_email ON marketing_subscribers (tenant_id, lower(email));
CREATE UNIQUE INDEX marketing_subscribers_token ON marketing_subscribers (token);

CREATE TABLE email_campaigns (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  name text NOT NULL CHECK (char_length(name) BETWEEN 1 AND 80),
  subject text NOT NULL CHECK (char_length(subject) BETWEEN 1 AND 160),
  body text NOT NULL CHECK (char_length(body) BETWEEN 1 AND 8000),
  status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'sending', 'sent')),
  sent_count integer NOT NULL DEFAULT 0,
  failed_count integer NOT NULL DEFAULT 0,
  sent_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);

CREATE TABLE campaign_sends (
  campaign_id uuid NOT NULL REFERENCES email_campaigns(id),
  subscriber_id uuid NOT NULL REFERENCES marketing_subscribers(id),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  ok boolean NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (campaign_id, subscriber_id)
);

-- A visitor opens a form or an unsubscribe link with no session. The token finds the row; only ids come back.
CREATE FUNCTION app_resolve_form(p_token text)
RETURNS TABLE (tenant_id uuid, form_id uuid)
LANGUAGE sql SECURITY DEFINER SET search_path = public AS $$
  SELECT tenant_id, id FROM lead_forms WHERE p_token <> '' AND token = p_token AND deleted_at IS NULL AND active
$$;
REVOKE ALL ON FUNCTION app_resolve_form(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_resolve_form(text) TO northcrest_app;

CREATE FUNCTION app_resolve_unsubscribe(p_token text)
RETURNS TABLE (tenant_id uuid, subscriber_id uuid)
LANGUAGE sql SECURITY DEFINER SET search_path = public AS $$
  SELECT tenant_id, id FROM marketing_subscribers WHERE p_token <> '' AND token = p_token
$$;
REVOKE ALL ON FUNCTION app_resolve_unsubscribe(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_resolve_unsubscribe(text) TO northcrest_app;
"""
    )
    for table in _TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY tenant_isolation ON {table} USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant())")
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO northcrest_app")
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO northcrest_worker")


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS app_resolve_unsubscribe(text)")
    op.execute("DROP FUNCTION IF EXISTS app_resolve_form(text)")
    for table in reversed(_TABLES):
        op.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
