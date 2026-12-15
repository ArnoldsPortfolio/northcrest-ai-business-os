"""Run a harness flow for the signed-in tenant. Sends stay on the mock ports."""

from typing import cast

from fastapi import APIRouter, HTTPException, Request
from northcrest_harness.session import StaffSession
from northcrest_tenancy.binding import reject_body_tenant
from northcrest_workflows.flows.runner import run_flow
from pydantic import BaseModel, Field

from northcrest_api.serialize import jsonable

router = APIRouter(prefix="/v1/harness", tags=["harness"])


class HarnessBody(BaseModel):
    flow: str
    text: str = ""
    name: str = ""
    service: str = ""
    phone: str = ""
    email: str = ""
    after_hours: bool = False
    sms_consent: bool = False
    email_consent: bool = False
    quiet_hours: bool = False
    do_not_contact: bool = False
    draft_approved: bool = False
    reason: str = ""
    error_kind: str = ""
    impacts_customer: bool = False
    emergency: str = ""
    tenant_id: str | None = None
    extra: dict = Field(default_factory=dict)


@router.post("/runs", summary="Run one harness flow for the session tenant")
def run(body: HarnessBody, request: Request) -> dict:
    from northcrest_api.main import current_user

    user = current_user(request)
    payload = body.model_dump()
    reject_body_tenant(payload, user)
    payload.pop("extra", None)
    payload.update(body.extra)
    session = StaffSession(user.tenant_id, user.role, user.user_id)
    try:
        result = _run(body.flow, payload, session)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown flow") from exc
    return cast(dict, jsonable(result.snapshot()))


def _run(flow: str, payload: dict, session: StaffSession):
    if flow == "F13":
        from northcrest_workflows.flows.follow_up import run_follow_up

        return run_follow_up(payload, session, _FollowUpModel(), {"snapshot": _PlanSnapshot()})
    if flow == "F3":
        from northcrest_workflows.flows.voice import run_voice

        return run_voice(payload, session, _VoiceModel(), {"snapshot": _PlanSnapshot(), "confirm_slot": _PlanSnapshot()})
    if flow == "personal_assistant":
        from northcrest_harness.assistant_turn import run_assistant

        return run_assistant(payload, session, _AssistantModel(), {"fleet_counts": _PlanSnapshot()})
    return _flow_with_records(flow, payload, session)


def _flow_with_records(flow: str, payload: dict, session: StaffSession):
    from northcrest_db.consent_records import ConsentRepository
    from northcrest_db.session import tenant_connection
    from northcrest_harness.registry import default_tools

    from northcrest_api.main import settings

    with tenant_connection(settings().database_url, session.tenant_id) as conn:
        return run_flow(flow, payload, session, default_tools(ConsentRepository(conn)))


class _FollowUpModel:
    """Local stand-in. It does not call a paid model or a mailbox."""

    def next_action(self, message: str, observations: tuple[str, ...]) -> dict:
        _ = (message, observations)
        return {"type": "final", "text": "Thanks. A person will confirm the priced plan."}


class _PlanSnapshot:
    def read(self, _arguments: dict) -> str:
        return "catalog plan"


class _VoiceModel:
    def next_action(self, message: str, observations: tuple[str, ...]) -> dict:
        _ = (message, observations)
        return {"type": "final", "text": "I can repeat that. I have not booked it."}


class _AssistantModel:
    def next_action(self, message: str, observations: tuple[str, ...]) -> dict:
        _ = (message, observations)
        return {"type": "final", "text": "Here is the read-only count."}
