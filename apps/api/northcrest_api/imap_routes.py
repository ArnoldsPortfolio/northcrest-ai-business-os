"""Connect any mailbox by IMAP and SMTP. Owners connect; sync, disconnect and reply are shared with Gmail (see gmail_routes)."""

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from northcrest_adapters.imap import ImapError, ServerSettings
from northcrest_core.sealed import sealing_ready
from northcrest_db.session import tenant_connection
from pydantic import BaseModel, Field

from northcrest_api import imap_service
from northcrest_api.gmail_routes import _dsn, _user, sync_in_background

router = APIRouter(prefix="/v1/mail", tags=["mail"])


class ImapBody(BaseModel):
    address: str = Field(max_length=200)
    username: str = Field(default="", max_length=200)
    password: str = Field(max_length=500, repr=False)
    imap_host: str = Field(max_length=253)
    imap_port: int = 993
    smtp_host: str = Field(max_length=253)
    smtp_port: int = 465


@router.get("/imap/status")
def status(request: Request) -> dict:
    _user(request)
    return {"configured": sealing_ready()}


@router.post("/imap/connect")
def connect(body: ImapBody, request: Request, background: BackgroundTasks) -> dict:
    user = _user(request, owner_only=True)
    if not sealing_ready():
        raise HTTPException(status_code=503, detail="A mailbox cannot be connected until CONNECTOR_SECRET is set.")
    address = body.address.strip().lower()
    if "@" not in address or any(char in address for char in "\r\n <>,"):
        raise HTTPException(status_code=400, detail="Enter the full email address, like office@yourcompany.com.")
    if not body.password:
        raise HTTPException(status_code=400, detail="Enter the mailbox password. Many providers need an app password.")
    settings = ServerSettings(
        body.imap_host.strip().lower(), body.imap_port, body.smtp_host.strip().lower(), body.smtp_port, (body.username or address).strip()
    )
    try:
        imap_service.verify(settings, body.password)
        with tenant_connection(_dsn(), user.tenant_id) as conn:
            account_id = imap_service.connect(conn, user.user_id, address, settings, body.password)
    except ImapError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    background.add_task(sync_in_background, user.tenant_id, account_id)
    return {"id": account_id, "message": "Mailbox connected. Your recent conversations are loading."}
