"""Auth hardening: session version, hashed password-reset tokens, and login rate windows

Revision ID: 0052_auth_hardening
Revises: 0051_meta_ads
"""

from alembic import op

revision = "0052_auth_hardening"
down_revision = "0051_meta_ads"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(_UPGRADE)


def downgrade() -> None:
    op.execute(_DOWNGRADE)


_UPGRADE = """
ALTER TABLE users ADD COLUMN IF NOT EXISTS session_version integer NOT NULL DEFAULT 1;

DROP FUNCTION IF EXISTS app_authenticate(text);
CREATE FUNCTION app_authenticate(p_email text)
RETURNS TABLE (user_id uuid, tenant_id uuid, password_hash text, role text, full_name text, session_version integer)
LANGUAGE sql
SECURITY DEFINER
SET search_path = public
AS $$
  SELECT id, tenant_id, password_hash, role, full_name, session_version
  FROM users
  WHERE lower(email) = lower(p_email) AND deleted_at IS NULL
$$;
REVOKE ALL ON FUNCTION app_authenticate(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_authenticate(text) TO northcrest_app;

DROP FUNCTION IF EXISTS app_session_user(uuid);
CREATE FUNCTION app_session_user(p_user_id uuid)
RETURNS TABLE (user_id uuid, tenant_id uuid, role text, full_name text, session_version integer)
LANGUAGE sql
SECURITY DEFINER
SET search_path = public
AS $$
  SELECT id, tenant_id, role, full_name, session_version
  FROM users
  WHERE id = p_user_id AND deleted_at IS NULL
$$;
REVOKE ALL ON FUNCTION app_session_user(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_session_user(uuid) TO northcrest_app;

CREATE TABLE password_reset_tokens (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  user_id uuid NOT NULL REFERENCES users(id),
  token_hash text NOT NULL,
  expires_at timestamptz NOT NULL,
  used_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE UNIQUE INDEX password_reset_tokens_hash_live ON password_reset_tokens (token_hash) WHERE deleted_at IS NULL;
CREATE INDEX password_reset_tokens_user ON password_reset_tokens (user_id, created_at DESC);
CREATE INDEX password_reset_tokens_tenant ON password_reset_tokens (tenant_id, created_at DESC);
CREATE TRIGGER password_reset_tokens_updated BEFORE UPDATE ON password_reset_tokens
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();
ALTER TABLE password_reset_tokens ENABLE ROW LEVEL SECURITY;
ALTER TABLE password_reset_tokens FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON password_reset_tokens
  USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant());

CREATE TABLE auth_rate_windows (
  rate_key text PRIMARY KEY,
  window_start timestamptz NOT NULL,
  hit_count integer NOT NULL,
  expires_at timestamptz NOT NULL
);

CREATE FUNCTION app_begin_password_reset(p_email text, p_token_hash text, p_expires_at timestamptz)
RETURNS TABLE (user_id uuid, tenant_id uuid, email text)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  found users%ROWTYPE;
BEGIN
  SELECT * INTO found
  FROM users AS u
  WHERE lower(u.email) = lower(p_email) AND u.deleted_at IS NULL
  ORDER BY u.created_at
  LIMIT 1;
  IF found.id IS NULL THEN
    RETURN;
  END IF;
  UPDATE password_reset_tokens
  SET used_at = now()
  WHERE password_reset_tokens.user_id = found.id
    AND used_at IS NULL
    AND deleted_at IS NULL;
  INSERT INTO password_reset_tokens (tenant_id, user_id, token_hash, expires_at)
  VALUES (found.tenant_id, found.id, p_token_hash, p_expires_at);
  user_id := found.id;
  tenant_id := found.tenant_id;
  email := found.email;
  RETURN NEXT;
END;
$$;
REVOKE ALL ON FUNCTION app_begin_password_reset(text, text, timestamptz) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_begin_password_reset(text, text, timestamptz) TO northcrest_app;

CREATE FUNCTION app_finish_password_reset(p_token_hash text, p_password_hash text)
RETURNS TABLE (user_id uuid, tenant_id uuid, outcome text)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  token_row password_reset_tokens%ROWTYPE;
BEGIN
  SELECT * INTO token_row
  FROM password_reset_tokens
  WHERE token_hash = p_token_hash AND deleted_at IS NULL
  FOR UPDATE;
  IF token_row.id IS NULL THEN
    outcome := 'invalid';
    RETURN NEXT;
    RETURN;
  END IF;
  IF token_row.used_at IS NOT NULL THEN
    outcome := 'used';
    RETURN NEXT;
    RETURN;
  END IF;
  IF token_row.expires_at <= now() THEN
    outcome := 'expired';
    RETURN NEXT;
    RETURN;
  END IF;
  UPDATE users
  SET password_hash = p_password_hash,
      session_version = session_version + 1
  WHERE id = token_row.user_id AND deleted_at IS NULL;
  UPDATE password_reset_tokens
  SET used_at = now()
  WHERE password_reset_tokens.user_id = token_row.user_id
    AND used_at IS NULL
    AND deleted_at IS NULL;
  user_id := token_row.user_id;
  tenant_id := token_row.tenant_id;
  outcome := 'ok';
  RETURN NEXT;
END;
$$;
REVOKE ALL ON FUNCTION app_finish_password_reset(text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_finish_password_reset(text, text) TO northcrest_app;

CREATE FUNCTION app_auth_rate_blocked(p_key text, p_limit integer)
RETURNS TABLE (blocked boolean, retry_after integer)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  window_row auth_rate_windows%ROWTYPE;
BEGIN
  SELECT * INTO window_row FROM auth_rate_windows WHERE rate_key = p_key;
  IF window_row.rate_key IS NULL OR window_row.expires_at <= now() OR window_row.hit_count < p_limit THEN
    blocked := false;
    retry_after := 0;
    RETURN NEXT;
    RETURN;
  END IF;
  blocked := true;
  retry_after := GREATEST(1, CEIL(EXTRACT(EPOCH FROM (window_row.expires_at - now())))::integer);
  RETURN NEXT;
END;
$$;
REVOKE ALL ON FUNCTION app_auth_rate_blocked(text, integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_auth_rate_blocked(text, integer) TO northcrest_app;

CREATE FUNCTION app_auth_rate_hit(p_key text, p_limit integer, p_window_seconds integer)
RETURNS TABLE (allowed boolean, retry_after integer)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  window_row auth_rate_windows%ROWTYPE;
  wait_seconds integer;
BEGIN
  SELECT * INTO window_row FROM auth_rate_windows WHERE rate_key = p_key FOR UPDATE;
  IF window_row.rate_key IS NULL OR window_row.expires_at <= now() THEN
    INSERT INTO auth_rate_windows (rate_key, window_start, hit_count, expires_at)
    VALUES (p_key, now(), 1, now() + make_interval(secs => p_window_seconds))
    ON CONFLICT (rate_key) DO UPDATE
      SET window_start = now(),
          hit_count = 1,
          expires_at = now() + make_interval(secs => p_window_seconds);
    allowed := true;
    retry_after := 0;
    RETURN NEXT;
    RETURN;
  END IF;
  IF window_row.hit_count >= p_limit THEN
    wait_seconds := GREATEST(1, CEIL(EXTRACT(EPOCH FROM (window_row.expires_at - now())))::integer);
    allowed := false;
    retry_after := wait_seconds;
    RETURN NEXT;
    RETURN;
  END IF;
  UPDATE auth_rate_windows SET hit_count = hit_count + 1 WHERE rate_key = p_key;
  allowed := true;
  retry_after := 0;
  RETURN NEXT;
END;
$$;
REVOKE ALL ON FUNCTION app_auth_rate_hit(text, integer, integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_auth_rate_hit(text, integer, integer) TO northcrest_app;

CREATE FUNCTION app_auth_rate_clear(p_key text)
RETURNS void
LANGUAGE sql
SECURITY DEFINER
SET search_path = public
AS $$
  DELETE FROM auth_rate_windows WHERE rate_key = p_key
$$;
REVOKE ALL ON FUNCTION app_auth_rate_clear(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_auth_rate_clear(text) TO northcrest_app;
"""

_DOWNGRADE = """
DROP FUNCTION IF EXISTS app_auth_rate_clear(text);
DROP FUNCTION IF EXISTS app_auth_rate_blocked(text, integer);
DROP FUNCTION IF EXISTS app_auth_rate_hit(text, integer, integer);
DROP FUNCTION IF EXISTS app_finish_password_reset(text, text);
DROP FUNCTION IF EXISTS app_begin_password_reset(text, text, timestamptz);
DROP TABLE IF EXISTS auth_rate_windows;
DROP TABLE IF EXISTS password_reset_tokens;

DROP FUNCTION IF EXISTS app_authenticate(text);
CREATE FUNCTION app_authenticate(p_email text)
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
GRANT EXECUTE ON FUNCTION app_authenticate(text) TO northcrest_app;

DROP FUNCTION IF EXISTS app_session_user(uuid);
CREATE FUNCTION app_session_user(p_user_id uuid)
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

ALTER TABLE users DROP COLUMN IF EXISTS session_version;
"""
