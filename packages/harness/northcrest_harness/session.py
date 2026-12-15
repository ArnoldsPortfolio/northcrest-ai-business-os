"""The tenant on a harness run comes from the staff session, never from the payload."""

from dataclasses import dataclass


@dataclass(frozen=True)
class StaffSession:
    tenant_id: str
    role: str
    user_id: str = ""


def stamp_session(payload: dict, session: StaffSession) -> dict:
    """Copy the payload and replace any client tenant id with the session tenant."""
    state = {key: value for key, value in payload.items() if key != "tenant_id"}
    state["tenant_id"] = session.tenant_id
    state["role"] = session.role
    return state
