"""Personal Assistant Agent HTTP routes. The tenant comes from the session cookie."""

import base64
import json
from collections.abc import Iterator
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response, StreamingResponse
from northcrest_assistant.access import AssistantAccess
from northcrest_assistant.attachments import MAX_FILES, default_text
from northcrest_assistant.errors import (
    AssistantForbidden,
    AssistantNotFound,
    AssistantRejected,
    VoiceLimited,
    VoiceRejected,
    VoiceUnavailable,
    VoiceUpstreamError,
)
from northcrest_core.pilot import PilotCapExceeded
from northcrest_db.chat_attachment_store import ChatAttachmentStore
from northcrest_db.pilot_usage import PilotUsage, capped_mailer
from northcrest_db.session import tenant_connection
from northcrest_tenancy.binding import reject_body_tenant
from pydantic import BaseModel

from northcrest_api.assistant_wiring import build_assistant, build_listen_preference, build_personality, build_voice_binding
from northcrest_api.serialize import jsonable

router = APIRouter(prefix="/v1/assistant", tags=["assistant"])


class ThreadBody(BaseModel):
    channel: str = "text"
    agent_key: str | None = None
    tenant_id: str | None = None


class DepartmentBody(BaseModel):
    enabled: list[str]
    tenant_id: str | None = None


class RenameBody(BaseModel):
    title: str
    tenant_id: str | None = None


class MessageBody(BaseModel):
    text: str
    modality: str = "text"
    tenant_id: str | None = None
    edit_message_id: str | None = None
    attachment_ids: list[str] = []


class VoiceSessionBody(BaseModel):
    audio_base64: str = ""
    tenant_id: str | None = None


class SpeakBody(BaseModel):
    text: str
    voice_id: str | None = None
    tenant_id: str | None = None


class ListenBody(BaseModel):
    auto_activate: bool
    tenant_id: str | None = None


class OutboundBody(BaseModel):
    channel: str
    address: str
    body: str
    confirm: bool = False
    tenant_id: str | None = None


class PersonalityBody(BaseModel):
    preset: str | None = None
    role_summary: str | None = None
    tenant_id: str | None = None


@router.get("/status")
def assistant_status(request: Request) -> dict:
    return _call(request, None, lambda service, user: service.status(user.role))


@router.get("/agents")
def list_agents(request: Request) -> dict:
    return _call(request, None, lambda service, user: service.agents(user.role))


@router.put("/departments")
def save_departments(body: DepartmentBody, request: Request) -> dict:
    payload = body.model_dump()
    return _call(request, payload, lambda service, user: service.save_departments(user.role, body.enabled))


@router.get("/agents/{agent_key}/profile")
def agent_profile(agent_key: str, request: Request) -> dict:
    return _call(request, None, lambda service, user: service.profile(user.role, user.user_id, agent_key))


@router.get("/agents/{agent_key}/personality")
def read_personality(agent_key: str, request: Request) -> dict:
    return _personality(request, None, lambda service, user: service.read(user.role, agent_key))


@router.put("/agents/{agent_key}/personality")
def save_personality(agent_key: str, body: PersonalityBody, request: Request) -> dict:
    payload = body.model_dump()
    return _personality(
        request,
        payload,
        lambda service, user: service.save(user.role, agent_key, body.preset, body.role_summary),
    )


@router.get("/threads")
def list_threads(request: Request, agent_key: str | None = None) -> dict:
    return _call(request, None, lambda service, user: service.list_threads(user.role, user.user_id, agent_key))


@router.post("/threads")
def create_thread(body: ThreadBody, request: Request) -> dict:
    payload = body.model_dump()
    return _call(
        request,
        payload,
        lambda service, user: service.open_thread(user.role, user.user_id, body.channel, body.agent_key),
    )


@router.patch("/threads/{thread_id}")
def rename_thread(thread_id: str, body: RenameBody, request: Request) -> dict:
    checked = _thread_id(thread_id)
    payload = body.model_dump()
    return _call(request, payload, lambda service, user: service.rename_thread(user.role, user.user_id, checked, body.title))


@router.delete("/threads/{thread_id}")
def delete_thread(thread_id: str, request: Request) -> dict:
    checked = _thread_id(thread_id)
    return _call(request, None, lambda service, user: service.delete_thread(user.role, user.user_id, checked))


@router.get("/threads/{thread_id}")
def get_thread(thread_id: str, request: Request) -> dict:
    checked = _thread_id(thread_id)
    return _call(request, None, lambda service, user: service.thread(user.role, user.user_id, checked))


@router.post("/threads/{thread_id}/messages")
def send_message(thread_id: str, body: MessageBody, request: Request) -> dict:
    checked = _thread_id(thread_id)
    payload = body.model_dump()
    return _call(
        request,
        payload,
        lambda service, user: service.send(user.role, user.user_id, checked, body.text, body.modality, user.tenant_id),
    )


@router.post("/threads/{thread_id}/stream")
def stream_message(thread_id: str, body: MessageBody, request: Request) -> StreamingResponse:
    checked = _thread_id(thread_id)
    user, database_url = _session(request)
    _guard(user.role)
    reject_body_tenant(body.model_dump(), user)
    try:
        with tenant_connection(database_url, user.tenant_id) as conn:
            PilotUsage(conn).require_tokens()
    except PilotCapExceeded as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    return StreamingResponse(
        _events(database_url, user, checked, body.text, body.modality, body.edit_message_id, body.attachment_ids),
        media_type="text/event-stream",
        headers={"cache-control": "no-cache", "x-accel-buffering": "no"},
    )


@router.post("/threads/{thread_id}/voice")
def voice_session(thread_id: str, body: VoiceSessionBody, request: Request) -> dict:
    checked = _thread_id(thread_id)
    payload = body.model_dump()
    try:
        audio = base64.b64decode(body.audio_base64) if body.audio_base64 else b""
    except Exception:
        audio = b""
    return _call(
        request,
        payload,
        lambda service, user: service.voice_session(user.role, user.user_id, checked, audio),
    )


@router.get("/suggestions")
def list_suggestions(request: Request) -> dict:
    return _call(request, None, lambda service, user: service.suggestions(user.role))


@router.get("/listen")
def read_listen(request: Request) -> dict:
    return _preference(request, None, lambda service, user: service.read(user.role, user.user_id))


@router.put("/listen")
def save_listen(body: ListenBody, request: Request) -> dict:
    payload = body.model_dump()
    return _preference(
        request,
        payload,
        lambda service, user: service.save(user.role, user.user_id, body.auto_activate),
    )


@router.post("/outbound")
def confirm_outbound(body: OutboundBody, request: Request) -> dict:
    payload = body.model_dump()
    user, database_url = _session(request)
    _guard(user.role)
    reject_body_tenant(payload, user)
    from northcrest_assistant.outbound import OwnerSend
    from northcrest_db.consent_records import ConsentRepository
    from northcrest_db.repositories import MessageRepository

    try:
        with tenant_connection(database_url, user.tenant_id) as conn:
            result = OwnerSend(ConsentRepository(conn), MessageRepository(conn)).confirm(user.role, body.channel, body.address, body.body, body.confirm)
            if result.get("sent"):
                _claim_outbound(conn, body.channel, True)
    except AssistantForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except AssistantRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PilotCapExceeded as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    return result


@router.get("/approvals")
def approvals(request: Request) -> dict:
    """What waits on a person, what the agents did lately, and the standing "always allow" rules."""
    from northcrest_adapters.action_log import PostgresActionLog
    from northcrest_adapters.action_store import PostgresActionStore
    from northcrest_adapters.approval_rules import PostgresApprovalRules
    from northcrest_assistant.action_service import present_action
    from northcrest_assistant.approval_policy import can_approve

    user, database_url = _session(request)
    _guard(user.role)
    with tenant_connection(database_url, user.tenant_id) as conn:
        rows = PostgresActionStore(conn).pending(50)
        pending = [
            {**present_action(row), "fields": row["args"], "expires_at": row["expires_at"], "can_answer": can_approve(user.role, str(row["kind"]))}
            for row in rows
        ]
        recent = PostgresActionLog(conn).recent(100)
        rules = PostgresApprovalRules(conn).listed()
    return jsonable({"pending": pending, "recent": recent, "rules": rules})


class RuleBody(BaseModel):
    kind: str
    action_id: str = ""


@router.post("/approval-rules")
def allow_always(request: Request, body: RuleBody) -> dict:
    """ "Always allow" for one kind of planned action. Money kinds are capped at the amount of the one just approved, rounded up, and never past $5,000."""
    from northcrest_adapters.action_store import PostgresActionStore
    from northcrest_adapters.approval_rules import PostgresApprovalRules
    from northcrest_assistant import desk_intake
    from northcrest_assistant.approval_policy import can_approve, rule_amount

    user, database_url = _session(request)
    _guard(user.role)
    if not can_approve(user.role, body.kind):
        raise HTTPException(status_code=403, detail="Your role cannot set that rule.")
    with tenant_connection(database_url, user.tenant_id) as conn:
        total = None
        if body.kind == "create_quote":
            row = PostgresActionStore(conn).lock(_thread_id(body.action_id)) if body.action_id else None
            fields, reason = desk_intake.clean_quote((row or {}).get("args") or {})
            total = None if reason else fields["total"]
        PostgresApprovalRules(conn).allow(body.kind, rule_amount(body.kind, total), user.user_id)
        return jsonable({"rules": PostgresApprovalRules(conn).listed()})


@router.delete("/approval-rules/{kind}")
def stop_always(kind: str, request: Request) -> dict:
    from northcrest_adapters.approval_rules import PostgresApprovalRules
    from northcrest_assistant.approval_policy import can_approve

    user, database_url = _session(request)
    _guard(user.role)
    if not can_approve(user.role, kind):
        raise HTTPException(status_code=403, detail="Your role cannot change that rule.")
    with tenant_connection(database_url, user.tenant_id) as conn:
        PostgresApprovalRules(conn).remove(kind)
        return jsonable({"rules": PostgresApprovalRules(conn).listed()})


class ConfirmBody(BaseModel):
    edits: dict[str, str] = {}


class DeferBody(BaseModel):
    hours: int = 24


@router.post("/actions/{action_id}/confirm")
def confirm_action(action_id: str, request: Request, body: ConfirmBody | None = None) -> dict:
    edits = body.edits if body else None
    return _act(request, action_id, lambda service, user: service.confirm(user.role, user.user_id, action_id, edits))


@router.post("/actions/{action_id}/defer")
def defer_action(action_id: str, request: Request, body: DeferBody | None = None) -> dict:
    hours = body.hours if body else 24
    return _act(request, action_id, lambda service, user: service.defer(user.role, action_id, hours))


@router.post("/actions/{action_id}/cancel")
def cancel_action(action_id: str, request: Request) -> dict:
    return _act(request, action_id, lambda service, user: service.cancel(user.role, action_id))


def _act(request: Request, action_id: str, action) -> dict:
    from northcrest_adapters.action_log import PostgresActionLog
    from northcrest_adapters.action_store import PostgresActionStore
    from northcrest_adapters.desk_writer import PostgresDeskWriter
    from northcrest_adapters.email_smtp import SmtpMailer
    from northcrest_assistant.action_service import ActionService
    from northcrest_assistant.outbound import OwnerSend
    from northcrest_db.consent_records import ConsentRepository
    from northcrest_db.repositories import MessageRepository

    user, database_url = _session(request)
    _guard(user.role)
    _thread_id(action_id)
    try:
        with tenant_connection(database_url, user.tenant_id) as conn:
            outbound = OwnerSend(ConsentRepository(conn), MessageRepository(conn))
            mailer = capped_mailer(SmtpMailer.from_env(), conn)
            return jsonable(action(ActionService(PostgresActionStore(conn), outbound, mailer, PostgresActionLog(conn), PostgresDeskWriter(conn)), user))
    except AssistantNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except AssistantForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except AssistantRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PilotCapExceeded as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc


@router.get("/voice")
def voice_status(request: Request) -> dict:
    user, _database_url = _session(request)
    _guard(user.role)
    return build_voice_binding().describe()


@router.post("/voice")
def speak_reply(body: SpeakBody, request: Request) -> Response:
    user, _database_url = _session(request)
    _guard(user.role)
    tenant_id = reject_body_tenant(body.model_dump(), user)
    speech = build_voice_binding()
    try:
        clip = speech.speak(tenant_id, body.text, body.voice_id)
    except (VoiceLimited, VoiceRejected, VoiceUnavailable, VoiceUpstreamError) as exc:
        raise _speech_http(exc) from exc
    return Response(content=clip.content, media_type=clip.media_type, headers={"cache-control": "no-store"})


def _events(
    database_url: str, user, thread_id: str, text: str, modality: str, edit_message_id: str | None = None, attachment_ids: list[str] | None = None
) -> Iterator[str]:
    try:
        with tenant_connection(database_url, user.tenant_id) as conn:
            service = build_assistant(conn)
            files = _files_for_send(conn, user, thread_id, attachment_ids or [])
            if files and not (text or "").strip():
                text = default_text([item["name"] for item in files])
            if service.legacy_graph:
                result = service.send(user.role, user.user_id, thread_id, text, modality, user.tenant_id)
                yield _sse({"delta": result["reply"]["body"]})
                yield _sse({"done": True, "reply": result["reply"], "suggestions": result["suggestions"]})
                return
            for item in service.iter_live(user.role, user.user_id, thread_id, text, modality, edit_message_id, files):
                yield _sse({"delta": item} if isinstance(item, str) else {"activity": item})
            payload = service.live_payload()
            if files and payload.get("owner_message_id"):
                ChatAttachmentStore(conn).link([item["id"] for item in files], thread_id, payload["owner_message_id"])
            yield _sse({"done": True, **payload})
    except (AssistantNotFound, AssistantForbidden, AssistantRejected, PilotCapExceeded) as exc:
        yield _sse({"error": str(exc)})


def _files_for_send(conn, user, thread_id: str, ids: list[str]) -> list[dict]:
    if not ids:
        return []
    if len(ids) > MAX_FILES:
        raise AssistantRejected(f"Attach up to {MAX_FILES} files at a time.")
    try:
        clean = [str(UUID(item)) for item in ids]
    except ValueError:
        raise AssistantRejected("One of the attached files is not available. Add it again.") from None
    found = ChatAttachmentStore(conn).for_send(user.user_id, clean, thread_id)
    if len(found) != len(clean):
        raise AssistantRejected("One of the attached files is not available. Add it again.")
    return found


def _sse(payload: dict) -> str:
    return f"data: {json.dumps(jsonable(payload))}\n\n"


def _call(request: Request, body: dict | None, action) -> dict:
    user, database_url = _session(request)
    _guard(user.role)
    if body is not None:
        reject_body_tenant(body, user)
    try:
        with tenant_connection(database_url, user.tenant_id) as conn:
            result = action(build_assistant(conn), user)
    except AssistantNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except AssistantForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except AssistantRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PilotCapExceeded as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    payload = jsonable(result)
    if not isinstance(payload, dict):
        raise HTTPException(status_code=500, detail="The Personal Assistant Agent returned an unexpected response")
    return payload


def _personality(request: Request, body: dict | None, action) -> dict:
    user, database_url = _session(request)
    _guard(user.role)
    if body is not None:
        reject_body_tenant(body, user)
    try:
        with tenant_connection(database_url, user.tenant_id) as conn:
            result = action(build_personality(conn), user)
    except AssistantNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except AssistantForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except AssistantRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return jsonable(result)


def _preference(request: Request, body: dict | None, action) -> dict:
    user, database_url = _session(request)
    _guard(user.role)
    if body is not None:
        reject_body_tenant(body, user)
    try:
        with tenant_connection(database_url, user.tenant_id) as conn:
            result = action(build_listen_preference(conn), user)
    except AssistantForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return result


def _session(request: Request):
    from northcrest_api.main import current_user, settings

    user = current_user(request)
    return user, settings().database_url


def _guard(role: str) -> None:
    detail = AssistantAccess().refusal(role)
    if detail is None:
        return
    raise HTTPException(status_code=403, detail=detail)


def _thread_id(value: str) -> str:
    try:
        return str(UUID(value))
    except ValueError:
        raise HTTPException(status_code=404, detail="Thread not found") from None


def _claim_outbound(conn, channel: str, confirmed: bool) -> None:
    if not confirmed:
        return
    usage = PilotUsage(conn)
    if channel == "email":
        usage.claim_email()
        return
    if channel == "sms":
        usage.claim_sms()


def _speech_http(exc: Exception) -> HTTPException:
    if isinstance(exc, VoiceLimited):
        return HTTPException(status_code=429, detail=str(exc))
    if isinstance(exc, VoiceRejected):
        return HTTPException(status_code=400, detail=str(exc))
    if isinstance(exc, VoiceUnavailable):
        return HTTPException(status_code=503, detail=str(exc))
    reason = getattr(exc, "reason", "")
    return HTTPException(status_code=502, detail=f"Voice synthesis failed. {reason}".strip())
