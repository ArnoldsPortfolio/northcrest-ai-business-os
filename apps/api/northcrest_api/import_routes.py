"""Spreadsheet import. The tenant comes from the session cookie."""

import json
from uuid import UUID

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from northcrest_db.import_store import ImportStore
from northcrest_db.session import tenant_connection
from northcrest_imports.errors import ImportForbidden, ImportRejected
from northcrest_imports.service import ImportDesk
from northcrest_tenancy.binding import reject_body_tenant

from northcrest_api.serialize import jsonable

router = APIRouter(prefix="/v1/imports", tags=["imports"])


@router.post("/detect")
async def detect(request: Request, file: UploadFile = File(...)) -> dict:
    raw = await file.read()
    return _run(request, None, lambda desk, user: desk.detect(user.role, file.filename or "upload.csv", raw))


@router.get("/history")
def history(request: Request) -> dict:
    return _run(request, None, lambda desk, user: desk.history(user.role))


@router.post("/undo")
def undo(body: dict, request: Request) -> dict:
    batch_id = _record_id(str(body.get("batch_id") or ""))
    return _run(request, body, lambda desk, user: desk.undo(user.role, user.user_id, batch_id))


@router.post("/preview")
async def preview(
    request: Request,
    file: UploadFile = File(...),
    target: str = Form(...),
    mapping: str = Form("{}"),
    sheet: int = Form(0),
    tenant_id: str = Form(""),
) -> dict:
    raw = await file.read()
    chosen = _mapping(mapping)
    return _run(
        request,
        {"tenant_id": tenant_id or None},
        lambda desk, user: desk.preview(user.role, file.filename or "upload.csv", raw, target, chosen, sheet),
    )


@router.post("/dry-run")
async def dry_run(
    request: Request,
    file: UploadFile = File(...),
    target: str = Form(...),
    mapping: str = Form("{}"),
    sheet: int = Form(0),
    tenant_id: str = Form(""),
) -> dict:
    raw = await file.read()
    chosen = _mapping(mapping)
    return _run(
        request,
        {"tenant_id": tenant_id or None},
        lambda desk, user: desk.dry_run(user.role, user.user_id, file.filename or "upload.csv", raw, target, chosen, sheet),
    )


@router.post("/commit")
def commit(body: dict, request: Request) -> dict:
    batch_id = _record_id(str(body.get("batch_id") or ""))
    return _run(request, body, lambda desk, user: desk.commit(user.role, user.user_id, batch_id))


def _run(request: Request, body: dict | None, action) -> dict:
    from northcrest_api.main import current_user, settings

    user = current_user(request)
    if body is not None:
        reject_body_tenant(body, user)
    try:
        with tenant_connection(settings().database_url, user.tenant_id) as conn:
            result = action(ImportDesk(ImportStore(conn)), user)
    except ImportForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ImportRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return jsonable(result)


def _mapping(raw: str) -> dict[str, str]:
    try:
        loaded = json.loads(raw or "{}")
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="The column mapping is not valid.") from exc
    if not isinstance(loaded, dict):
        raise HTTPException(status_code=400, detail="The column mapping is not valid.")
    return {str(key): str(value) for key, value in loaded.items()}


def _record_id(value: str) -> str:
    try:
        return str(UUID(value))
    except ValueError:
        raise HTTPException(status_code=404, detail="Not found") from None
