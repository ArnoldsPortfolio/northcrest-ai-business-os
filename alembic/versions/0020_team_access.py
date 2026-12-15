"""Company invitations and the admin role. Existing owners, dispatchers, and technicians stay."""

from alembic import op

revision = "0020_team_access"
down_revision = "0019_marketing_spend"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(_WIDEN_ROLES)
    op.execute(_INVITES)
    op.execute(_ISOLATE)
    op.execute(_LAST_OWNER)
    op.execute(_SESSION_USER)
    op.execute(_CLAIM)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS users_protect_last_owner ON users")
    op.execute("DROP FUNCTION IF EXISTS protect_last_owner()")
    op.execute("DROP FUNCTION IF EXISTS app_claim_invite(text, text, text)")
    op.execute("DROP FUNCTION IF EXISTS app_session_user(uuid)")
    op.execute("DROP TABLE IF EXISTS staff_invites")
    op.execute("UPDATE users SET role = 'dispatcher' WHERE role = 'admin'")
    op.execute(_RESTORE_ROLES)


_WIDEN_ROLES = """
DO $$
DECLARE
  constraint_name text;
BEGIN
  SELECT con.conname INTO constraint_name
  FROM pg_constraint con
  JOIN pg_class rel ON rel.oid = con.conrelid
  JOIN pg_namespace nsp ON nsp.oid = rel.relnamespace
  JOIN pg_attribute att ON att.attrelid = rel.oid AND att.attnum = ANY (con.conkey)
  WHERE nsp.nspname = 'public'
    AND rel.relname = 'users'
    AND att.attname = 'role'
    AND con.contype = 'c';
  IF constraint_name IS NOT NULL THEN
    EXECUTE format('ALTER TABLE users DROP CONSTRAINT %I', constraint_name);
  END IF;
END $$;

ALTER TABLE users ADD CONSTRAINT users_role_check
  CHECK (role IN ('owner', 'admin', 'dispatcher', 'technician', 'platform_admin'));
"""

_INVITES = """
CREATE TABLE staff_invites (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  email text NOT NULL,
  full_name text NOT NULL DEFAULT '',
  role text NOT NULL CHECK (role IN ('owner', 'admin', 'technician')),
  token_hash text NOT NULL,
  expires_at timestamptz NOT NULL,
  accepted_at timestamptz,
  revoked_at timestamptz,
  invited_by uuid REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE UNIQUE INDEX staff_invites_token_live ON staff_invites (token_hash) WHERE deleted_at IS NULL;
CREATE UNIQUE INDEX staff_invites_pending_email
  ON staff_invites (tenant_id, lower(email))
  WHERE accepted_at IS NULL AND revoked_at IS NULL AND deleted_at IS NULL;
CREATE INDEX staff_invites_tenant_created ON staff_invites (tenant_id, created_at DESC);
CREATE TRIGGER staff_invites_updated BEFORE UPDATE ON staff_invites
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();
"""

_ISOLATE = """
ALTER TABLE staff_invites ENABLE ROW LEVEL SECURITY;
ALTER TABLE staff_invites FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation ON staff_invites;
CREATE POLICY tenant_isolation ON staff_invites
  USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant());
GRANT SELECT, INSERT, UPDATE, DELETE ON staff_invites TO northcrest_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON staff_invites TO northcrest_worker;
"""

_LAST_OWNER = """
CREATE OR REPLACE FUNCTION protect_last_owner() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  remaining integer;
BEGIN
  IF OLD.role = 'owner' AND OLD.deleted_at IS NULL
     AND (NEW.role <> 'owner' OR NEW.deleted_at IS NOT NULL) THEN
    SELECT count(*) INTO remaining
    FROM users
    WHERE tenant_id = OLD.tenant_id
      AND role = 'owner'
      AND deleted_at IS NULL
      AND id <> OLD.id;
    IF remaining < 1 THEN
      RAISE EXCEPTION 'last_owner' USING ERRCODE = 'check_violation';
    END IF;
  END IF;
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS users_protect_last_owner ON users;
CREATE TRIGGER users_protect_last_owner
  BEFORE UPDATE ON users
  FOR EACH ROW EXECUTE FUNCTION protect_last_owner();
"""

_SESSION_USER = """
CREATE OR REPLACE FUNCTION app_session_user(p_user_id uuid)
RETURNS TABLE (user_id uuid, tenant_id uuid, role text, full_name text)
LANGUAGE sql
SECURITY DEFINER
SET search_path = public
AS $$
  SELECT id, tenant_id, role, full_name
  FROM users
  WHERE id = p_user_id AND deleted_at IS NULL
$$;
REVOKE ALL ON FUNCTION app_session_user(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_session_user(uuid) TO northcrest_app;
"""

_CLAIM = """
CREATE OR REPLACE FUNCTION app_claim_invite(p_token_hash text, p_password_hash text, p_full_name text)
RETURNS TABLE (user_id uuid, tenant_id uuid, role text, full_name text, outcome text)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  invite staff_invites%ROWTYPE;
  new_id uuid;
  chosen_name text;
BEGIN
  SELECT * INTO invite
  FROM staff_invites
  WHERE token_hash = p_token_hash AND deleted_at IS NULL
  FOR UPDATE;

  IF NOT FOUND THEN
    outcome := 'missing';
    RETURN NEXT;
    RETURN;
  END IF;
  IF invite.revoked_at IS NOT NULL THEN
    outcome := 'revoked';
    RETURN NEXT;
    RETURN;
  END IF;
  IF invite.accepted_at IS NOT NULL THEN
    outcome := 'used';
    RETURN NEXT;
    RETURN;
  END IF;
  IF invite.expires_at <= now() THEN
    outcome := 'expired';
    RETURN NEXT;
    RETURN;
  END IF;

  chosen_name := left(
    COALESCE(NULLIF(btrim(p_full_name), ''), NULLIF(btrim(invite.full_name), ''), 'Team member'),
    120
  );

  BEGIN
    INSERT INTO users (tenant_id, email, full_name, role, password_hash)
    VALUES (invite.tenant_id, invite.email, chosen_name, invite.role, p_password_hash)
    RETURNING id INTO new_id;

    IF invite.role = 'technician' THEN
      INSERT INTO technicians (tenant_id, full_name, skills, user_id)
      VALUES (invite.tenant_id, chosen_name, '{}', new_id);
    END IF;

    UPDATE staff_invites SET accepted_at = now() WHERE id = invite.id;
  EXCEPTION
    WHEN unique_violation THEN
      outcome := 'already_member';
      RETURN NEXT;
      RETURN;
  END;

  user_id := new_id;
  tenant_id := invite.tenant_id;
  role := invite.role;
  full_name := chosen_name;
  outcome := 'accepted';
  RETURN NEXT;
END;
$$;
REVOKE ALL ON FUNCTION app_claim_invite(text, text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_claim_invite(text, text, text) TO northcrest_app;
"""

_RESTORE_ROLES = """
ALTER TABLE users DROP CONSTRAINT IF EXISTS users_role_check;
ALTER TABLE users ADD CONSTRAINT users_role_check
  CHECK (role IN ('owner', 'dispatcher', 'technician', 'platform_admin'));
"""
