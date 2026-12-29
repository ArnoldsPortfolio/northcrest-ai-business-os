"""Files sent in an assistant chat: upload, open, and list for a thread. The company comes from the session."""

import logging
import os
from uuid import UUID

from fastapi import APIRouter, File, HTTPException, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from northcrest_adapters.action_log import PostgresActionLog
from northcrest_adapters.assistant_store import AssistantThreadStore
from northcrest_adapters.clamav import ClamScanner
from northcrest_assistant.attachments import LIMITS, AttachmentRejected, check, extract_text
from northcrest_db.chat_attachment_store import TENANT_STORAGE_LIMIT, ChatAttachmentStore
from northcrest_db.session import tenant_connection

logger = logging.getLogger("northcrest.assistant")
router = APIRouter(prefix="/v1/assistant", tags=["assistant-attachments"])


@router.post("/attachments")
async def upload(request: Request, file: UploadFile = File(...)) -> dict:
    user, database_url = _session(request)
    data = await _read_limited(file)
    try:
        found, name = check(file.filename or "", data)
    except AttachmentRejected as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    scan_status = await run_in_threadpool(_virus_check, database_url, user, name, data)
    text = extract_text(found, data)
    with tenant_connection(database_url, user.tenant_id) as conn:
        store = ChatAttachmentStore(conn)
        if store.used_bytes() + len(data) > TENANT_STORAGE_LIMIT:
            raise HTTPException(status_code=413, detail="Your company's chat file storage is full. Ask your Northcrest admin.")
        return store.save(user.user_id, name, found.kind, found.content_type, data, text, scan_status)


@router.get("/attachments/{attachment_id}")
def open_file(attachment_id: str, request: Request) -> Response:
    user, database_url = _session(request)
    with tenant_connection(database_url, user.tenant_id) as conn:
        item = ChatAttachmentStore(conn).get(_uuid(attachment_id))
    if item is None or item["user_id"] != user.user_id:
        raise HTTPException(status_code=404, detail="File not found")
    # Photos and videos show in the page. Documents download. The type comes from the file's bytes, never from the browser.
    disposition = "inline" if item["kind"] in ("image", "video") else "attachment"
    safe = item["name"].replace('"', "").replace("\r", "").replace("\n", "")
    return Response(
        content=item["data"],
        media_type=item["content_type"],
        headers={
            "Cache-Control": "private, max-age=3600",
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": f'{disposition}; filename="{safe}"',
            "Content-Security-Policy": "default-src 'none'; sandbox",
        },
    )


@router.get("/threads/{thread_id}/attachments")
def thread_files(thread_id: str, request: Request) -> dict:
    user, database_url = _session(request)
    with tenant_connection(database_url, user.tenant_id) as conn:
        if AssistantThreadStore(conn).get_thread(_uuid(thread_id), user.user_id) is None:
            raise HTTPException(status_code=404, detail="Thread not found")
        return {"items": ChatAttachmentStore(conn).for_thread(_uuid(thread_id))}


def _virus_check(database_url: str, user, name: str, data: bytes) -> str:
    """Returns the status to store. Raises 422 for an unsafe file and 503 when the file cannot be checked."""
    scanner = ClamScanner.from_env()
    if scanner is None:
        if _scan_required():
            raise HTTPException(status_code=503, detail="File checking is not set up yet. Ask your Northcrest admin.")
        return "unscanned"
    result = scanner.scan(data)
    if result.status == "clean":
        return "clean"
    if result.status == "infected":
        logger.warning("chat file blocked: %s (%s)", name, result.detail)
        _ledger_block(database_url, user, name, result.detail)
        raise HTTPException(status_code=422, detail="That file was blocked because it looks unsafe.")
    logger.error("chat file scan failed: %s", result.detail)
    raise HTTPException(status_code=503, detail="We could not check that file for viruses right now. Try again in a minute.")


def _scan_required() -> bool:
    if os.environ.get("CHAT_FILES_ALLOW_UNSCANNED", "").strip() == "1":
        return False
    return os.environ.get("NORTHCREST_ENV", "local") in {"production", "staging"}


def _ledger_block(database_url: str, user, name: str, signature: str) -> None:
    try:
        with tenant_connection(database_url, user.tenant_id) as conn:
            PostgresActionLog(conn).record(
                {
                    "tool": "block_chat_file",
                    "level": 1,
                    "approval": "owner_request",
                    "summary": "Blocked an unsafe chat file",
                    "args": {"file": name, "signature": signature},
                    "state": "completed",
                    "actor": user.user_id,
                    "agent_key": "assistant",
                }
            )
    except Exception:
        logger.exception("blocked chat file was not written to the ledger")


async def _read_limited(file: UploadFile) -> bytes:
    limit = max(LIMITS.values())
    chunks: list[bytes] = []
    total = 0
    while True:
        block = await file.read(65536)
        if not block:
            return b"".join(chunks)
        total += len(block)
        if total > limit:
            raise HTTPException(status_code=413, detail="That file is too large. Photos and documents can be 10 MB, videos 25 MB.")
        chunks.append(block)


def _session(request: Request):
    from northcrest_assistant.access import AssistantAccess

    from northcrest_api.main import current_user, settings

    user = current_user(request)
    detail = AssistantAccess().refusal(user.role)
    if detail is not None:
        raise HTTPException(status_code=403, detail=detail)
    return user, settings().database_url


def _uuid(value: str) -> str:
    try:
        return str(UUID(value))
    except ValueError:
        raise HTTPException(status_code=404, detail="Not found") from None
