"""Team rows. Tenant id is app_tenant(), never a parameter."""

import json

from psycopg import Connection
from psycopg.errors import UniqueViolation


class TeamStore:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def company_name(self) -> str:
        row = self._conn.execute("SELECT name FROM tenants WHERE id = app_tenant() AND deleted_at IS NULL").fetchone()
        return str(row["name"]) if row else ""

    def find_member_by_email(self, email: str) -> dict | None:
        row = self._conn.execute(
            """
            SELECT id, email, full_name, role
            FROM users
            WHERE lower(email) = %(email)s AND deleted_at IS NULL
            """,
            {"email": email},
        ).fetchone()
        return dict(row) if row else None

    def insert_invite(self, email: str, full_name: str, role: str, token_hash: str, invited_by: str) -> dict | None:
        self._conn.execute("SAVEPOINT staff_invite")
        try:
            row = self._conn.execute(
                """
                INSERT INTO staff_invites (
                  tenant_id, email, full_name, role, token_hash, expires_at, invited_by
                )
                VALUES (
                  app_tenant(), %(email)s, %(full_name)s, %(role)s, %(token_hash)s,
                  now() + interval '7 days', %(invited_by)s
                )
                RETURNING id, email, full_name, role, expires_at
                """,
                {
                    "email": email,
                    "full_name": full_name,
                    "role": role,
                    "token_hash": token_hash,
                    "invited_by": invited_by,
                },
            ).fetchone()
        except UniqueViolation:
            self._conn.execute("ROLLBACK TO SAVEPOINT staff_invite")
            return None
        self._conn.execute("RELEASE SAVEPOINT staff_invite")
        return dict(row) if row else None

    def pending_invites(self) -> list[dict]:
        rows = self._conn.execute(
            """
            SELECT id, email, full_name, role, expires_at
            FROM staff_invites
            WHERE deleted_at IS NULL AND accepted_at IS NULL AND revoked_at IS NULL
            ORDER BY created_at DESC
            """
        ).fetchall()
        return [dict(row) for row in rows]

    def members(self) -> list[dict]:
        rows = self._conn.execute(
            """
            SELECT u.id, u.email, u.full_name, u.role, a.updated_at AS avatar_updated_at
            FROM users u
            LEFT JOIN user_avatars a ON a.user_id = u.id AND a.deleted_at IS NULL
            WHERE u.deleted_at IS NULL
            ORDER BY u.full_name
            """
        ).fetchall()
        return [dict(row) for row in rows]

    def member(self, user_id: str) -> dict | None:
        row = self._conn.execute(
            """
            SELECT u.id, u.email, u.full_name, u.role, a.updated_at AS avatar_updated_at
            FROM users u
            LEFT JOIN user_avatars a ON a.user_id = u.id AND a.deleted_at IS NULL
            WHERE u.id = %(id)s AND u.deleted_at IS NULL
            """,
            {"id": user_id},
        ).fetchone()
        return dict(row) if row else None

    def owner_count(self) -> int:
        row = self._conn.execute("SELECT count(*) AS owners FROM users WHERE role = 'owner' AND deleted_at IS NULL").fetchone()
        return int(row["owners"]) if row else 0

    def set_role(self, user_id: str, role: str) -> None:
        self._conn.execute(
            "UPDATE users SET role = %(role)s WHERE id = %(id)s AND deleted_at IS NULL",
            {"role": role, "id": user_id},
        )

    def ensure_technician(self, user_id: str, full_name: str) -> None:
        self._conn.execute(
            """
            INSERT INTO technicians (tenant_id, full_name, skills, user_id)
            SELECT app_tenant(), %(full_name)s, '{}', %(user_id)s
            WHERE NOT EXISTS (
              SELECT 1 FROM technicians WHERE user_id = %(user_id)s AND deleted_at IS NULL
            )
            """,
            {"full_name": full_name, "user_id": user_id},
        )

    def remove_member(self, user_id: str) -> bool:
        result = self._conn.execute(
            "UPDATE users SET deleted_at = now() WHERE id = %(id)s AND deleted_at IS NULL",
            {"id": user_id},
        )
        return int(result.rowcount) == 1

    def revoke_invite(self, invite_id: str) -> bool:
        result = self._conn.execute(
            """
            UPDATE staff_invites
            SET revoked_at = now()
            WHERE id = %(id)s AND deleted_at IS NULL AND accepted_at IS NULL AND revoked_at IS NULL
            """,
            {"id": invite_id},
        )
        return int(result.rowcount) == 1


class OutboxInviteMail:
    """Queues the invitation on the existing outbox. Nothing is sent to a mail provider."""

    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def send_invite(self, letter) -> None:
        payload = {
            "kind": "staff.invite",
            "email": letter.email,
            "role_label": letter.role_label,
            "company_name": letter.company_name,
            "accept_path": letter.accept_path,
            "expires_at": letter.expires_at,
        }
        self._conn.execute(
            """
            INSERT INTO outbox (tenant_id, topic, payload, idempotency_key)
            VALUES (app_tenant(), 'staff.invite', %(payload)s::jsonb, %(key)s)
            """,
            {"payload": json.dumps(payload), "key": f"staff.invite:{letter.invite_id}"},
        )


class InviteClaimStore:
    """Looks up an invitation by its hash. The company id comes from that row."""

    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def claim(self, token_hash: str, password_hash: str, full_name: str) -> dict:
        row = self._conn.execute(
            "SELECT * FROM app_claim_invite(%(token)s, %(password)s, %(name)s)",
            {"token": token_hash, "password": password_hash, "name": full_name},
        ).fetchone()
        return dict(row) if row else {"outcome": "missing"}
