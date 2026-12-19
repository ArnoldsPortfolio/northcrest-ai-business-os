"""The signed-in person's own account. Today: change my password."""

from fastapi import APIRouter, HTTPException, Request
from northcrest_adapters.action_log import PostgresActionLog
from northcrest_db.passwords import hash_password, verify_password
from northcrest_db.session import tenant_connection
from northcrest_team.addresses import PasswordChoice
from pydantic import BaseModel

router = APIRouter(prefix="/v1/account", tags=["account"])
_RULES = PasswordChoice()


class PasswordBody(BaseModel):
    current_password: str
    new_password: str


@router.put("/password")
def change_password(body: PasswordBody, request: Request) -> dict:
    from northcrest_api.main import current_user, settings

    user = current_user(request)
    refusal = _RULES.refusal(body.new_password)
    if refusal:
        raise HTTPException(status_code=400, detail=refusal)
    if body.new_password == body.current_password:
        raise HTTPException(status_code=400, detail="Choose a password you have not used just now.")
    with tenant_connection(settings().database_url, user.tenant_id) as conn:
        row = conn.execute("SELECT password_hash FROM users WHERE id = %s::uuid", (user.user_id,)).fetchone()
        if row is None or not verify_password(body.current_password, row["password_hash"]):
            raise HTTPException(status_code=403, detail="Your current password is not right.")
        conn.execute("UPDATE users SET password_hash = %s WHERE id = %s::uuid", (hash_password(body.new_password), user.user_id))
        PostgresActionLog(conn).record(
            {
                "tool": "change_password",
                "level": 2,
                "approval": "owner_request",
                "summary": "Changed own password",
                "args": {},
                "state": "completed",
                "actor": user.user_id,
                "agent_key": "owner",
            }
        )
    return {"changed": True}
