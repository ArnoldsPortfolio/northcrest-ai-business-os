"""Personal profile photos. The signed-in user can change only their own image."""

from uuid import UUID

from fastapi import APIRouter, File, HTTPException, Request, Response, UploadFile
from northcrest_adapters.action_log import PostgresActionLog
from northcrest_db.avatar_store import AvatarStore
from northcrest_db.session import tenant_connection
from northcrest_team.avatars import AvatarImage, AvatarRejected, ProfileAvatars

router = APIRouter(tags=["profile-avatar"])
_PHOTOS = ProfileAvatars()


@router.put("/v1/account/avatar")
async def replace_avatar(request: Request, file: UploadFile = File(...)) -> dict:
    user = _session(request)
    data = await _read_limited(file)
    return _change(
        user,
        "replace_profile_avatar",
        "Updated own profile photo",
        lambda store: _PHOTOS.replace(user.user_id, file.content_type or "", data, store),
        {"bytes": len(data)},
    )


@router.delete("/v1/account/avatar")
def remove_avatar(request: Request) -> dict:
    user = _session(request)
    return _change(
        user,
        "remove_profile_avatar",
        "Removed own profile photo",
        lambda store: _PHOTOS.remove(user.user_id, store),
        {},
    )


@router.get("/v1/account/avatar")
def own_avatar(request: Request) -> Response:
    user = _session(request)
    return _image(user.tenant_id, user.user_id)


@router.get("/v1/team/members/{user_id}/avatar")
def teammate_avatar(user_id: str, request: Request) -> Response:
    user = _session(request)
    return _image(user.tenant_id, _uuid(user_id))


def _session(request: Request):
    from northcrest_api.main import current_user

    return current_user(request)


def _change(user, tool: str, summary: str, action, args: dict) -> dict:
    from northcrest_api.main import settings

    try:
        with tenant_connection(settings().database_url, user.tenant_id) as conn:
            saved = action(AvatarStore(conn))
            _ledger(conn, user.user_id, tool, summary, args)
    except AvatarRejected as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    return saved


def _image(tenant_id: str, user_id: str) -> Response:
    from northcrest_api.main import settings

    try:
        with tenant_connection(settings().database_url, tenant_id) as conn:
            data, kind = _PHOTOS.bytes_for(user_id, AvatarStore(conn))
    except AvatarRejected as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    return Response(content=data, media_type=kind, headers=_HEADERS)


def _ledger(conn, user_id: str, tool: str, summary: str, args: dict) -> None:
    PostgresActionLog(conn).record(
        {
            "tool": tool,
            "level": 1,
            "approval": "owner_request",
            "summary": summary,
            "args": args,
            "state": "completed",
            "actor": user_id,
            "agent_key": "profile",
        }
    )


async def _read_limited(file: UploadFile) -> bytes:
    limit = AvatarImage.MAX_BYTES
    chunks: list[bytes] = []
    total = 0
    while True:
        block = await file.read(65536)
        if not block:
            return b"".join(chunks)
        total += len(block)
        if total > limit:
            raise HTTPException(status_code=413, detail="Profile photos need to be 5 MB or smaller.")
        chunks.append(block)


def _uuid(value: str) -> str:
    try:
        return str(UUID(value))
    except ValueError:
        raise HTTPException(status_code=404, detail="No profile photo is saved.") from None


_HEADERS = {
    "Cache-Control": "private, max-age=86400",
    "X-Content-Type-Options": "nosniff",
    "Content-Disposition": "inline",
}
