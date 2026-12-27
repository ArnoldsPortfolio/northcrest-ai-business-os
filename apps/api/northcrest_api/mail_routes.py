"""Business email dashboard HTTP. The tenant comes from the session cookie. Owners and dispatchers only."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from northcrest_adapters.gmail import GmailError
from northcrest_core.pilot import PilotCapExceeded
from northcrest_db.mail_analytics import MailAnalytics
from northcrest_db.mail_category import suggested_reply
from northcrest_db.mail_extras import MailExtras
from northcrest_db.mail_priority import follow_up_draft
from northcrest_db.mail_sample import ACCOUNTS, THREADS
from northcrest_db.mail_store import LISTS, MailNotFound, MailRejected, MailStore
from northcrest_db.mail_summary import MailSummary
from northcrest_db.session import tenant_connection
from pydantic import BaseModel

from northcrest_api import gmail_service, mailbox
from northcrest_api.intake_routes import _base_url
from northcrest_api.serialize import jsonable

router = APIRouter(prefix="/v1/mail", tags=["mail"])

ROLES = {"owner", "admin", "dispatcher", "platform_admin"}


class ReplyBody(BaseModel):
    body: str
    follow_up_days: int | None = None


class PriorityBody(BaseModel):
    priority: str | None = None


class NeedsReplyBody(BaseModel):
    needs_reply: bool


class FollowUpBody(BaseModel):
    at: str | None = None


class ImportantBody(BaseModel):
    email: str
    important: bool


class NoteBody(BaseModel):
    body: str


class CategoryBody(BaseModel):
    category: str | None = None


class NameBody(BaseModel):
    name: str


class TemplateBody(BaseModel):
    name: str
    body: str


class TaskBody(BaseModel):
    title: str
    due_at: str | None = None
    owner_id: str | None = None


class IncomingBody(BaseModel):
    body: str


class AssignBody(BaseModel):
    user_id: str | None = None


class SnoozeBody(BaseModel):
    until: str


@router.get("/overview")
def overview(request: Request, background: BackgroundTasks) -> dict:
    def build(store: MailStore, user) -> dict:
        from northcrest_api.gmail_routes import sync_in_background

        for account_id in gmail_service.stale_accounts(store):
            background.add_task(sync_in_background, user.tenant_id, account_id)
        summary = MailSummary(store._conn, store)
        since = summary.visit(user.user_id)
        return {
            "counts": store.counts(),
            "summary": summary.build(since, user.user_id),
            "accounts": [{**account, "failed": bool(account["sync_error"])} for account in store.accounts()],
            "members": store.members(),
            "categories": MailExtras(store).categories(),
            "me": {"id": user.user_id, "full_name": user.full_name},
        }

    return _run(request, build)


@router.get("/threads")
def threads(
    request: Request,
    list: str = "inbox",
    account: str | None = None,
    category: str | None = None,
    status: str | None = None,
    sender: str | None = None,
    owner: str | None = None,
    since: str | None = None,
    until: str | None = None,
    q: str | None = None,
    sort: str = "priority",
) -> dict:
    if list not in LISTS:
        raise HTTPException(status_code=400, detail="Unknown list")
    filters = {
        "list": list,
        "account_id": _record_id(account) if account else None,
        "category": category or None,
        "status": status if status in {"open", "waiting", "snoozed", "resolved"} else None,
        "sender": sender or None,
        "owner": owner if owner == "unassigned" else (_record_id(owner) if owner else None),
        "since": _instant(since) if since else None,
        "until": _instant(until) if until else None,
        "q": q,
        "sort": sort,
    }
    return _run(request, lambda store, user: {"threads": [_card(row) for row in store.threads(filters)]})


@router.get("/analytics")
def analytics(request: Request, since: str | None = None, until: str | None = None) -> dict:
    return _run(request, lambda store, user: MailAnalytics(store).report(since, until))


@router.get("/analytics/conversations")
def analytics_conversations(
    request: Request, metric: str, since: str | None = None, until: str | None = None, owner: str | None = None, day: str | None = None
) -> dict:
    who = owner if owner == "unassigned" else (_record_id(owner) if owner else None)
    return _run(request, lambda store, user: {"threads": [_card(row) for row in MailAnalytics(store).conversations(metric, since, until, who, day)]})


@router.get("/threads/{thread_id}")
def thread(thread_id: str, request: Request) -> dict:
    checked = _record_id(thread_id)
    return _run(request, lambda store, user: _full(store.thread(checked), user.full_name))


@router.post("/threads/{thread_id}/reply")
def reply(thread_id: str, body: ReplyBody, request: Request) -> dict:
    checked = _record_id(thread_id)

    def send(store: MailStore, user) -> dict:
        external_id = None
        thread = store.thread(checked)
        if thread.get("account_provider") == "webhook":
            raise MailRejected("This inbox only receives mail. Reply from your own mail app.")
        if thread.get("account_provider") in mailbox.SERVICES:
            if not body.body.strip():
                raise MailRejected("Write a reply first.")
            external_id = mailbox.send_reply(store._conn, thread, body.body.strip(), _base_url(request))
        return _full(store.reply(checked, user.user_id, body.body, _days(body.follow_up_days), external_id=external_id), user.full_name)

    return _run(request, send)


@router.post("/threads/{thread_id}/assign")
def assign(thread_id: str, body: AssignBody, request: Request) -> dict:
    checked = _record_id(thread_id)
    owner = _record_id(body.user_id) if body.user_id else None
    return _run(request, lambda store, user: _full(store.assign(checked, owner, user.user_id), user.full_name))


@router.post("/threads/{thread_id}/snooze")
def snooze(thread_id: str, body: SnoozeBody, request: Request) -> dict:
    checked = _record_id(thread_id)
    until = _instant(body.until)
    return _run(request, lambda store, user: _full(store.snooze(checked, until, user.user_id), user.full_name))


@router.post("/threads/{thread_id}/resolve")
def resolve(thread_id: str, request: Request) -> dict:
    checked = _record_id(thread_id)
    return _run(request, lambda store, user: _full(store.resolve(checked, user.user_id), user.full_name))


@router.post("/threads/{thread_id}/reopen")
def reopen(thread_id: str, request: Request) -> dict:
    checked = _record_id(thread_id)
    return _run(request, lambda store, user: _full(store.reopen(checked, user.user_id), user.full_name))


@router.post("/threads/{thread_id}/priority")
def priority(thread_id: str, body: PriorityBody, request: Request) -> dict:
    checked = _record_id(thread_id)
    return _run(request, lambda store, user: _full(store.set_priority(checked, body.priority, user.user_id), user.full_name))


@router.post("/threads/{thread_id}/needs-reply")
def needs_reply(thread_id: str, body: NeedsReplyBody, request: Request) -> dict:
    checked = _record_id(thread_id)
    return _run(request, lambda store, user: _full(store.set_needs_reply(checked, body.needs_reply), user.full_name))


@router.post("/threads/{thread_id}/follow-up")
def follow_up(thread_id: str, body: FollowUpBody, request: Request) -> dict:
    checked = _record_id(thread_id)
    at = _instant(body.at) if body.at else None
    return _run(request, lambda store, user: _full(store.set_follow_up(checked, at), user.full_name))


@router.post("/threads/{thread_id}/notes")
def add_note(thread_id: str, body: NoteBody, request: Request) -> dict:
    checked = _record_id(thread_id)
    return _run(request, lambda store, user: _full(store.add_note(checked, user.user_id, body.body), user.full_name))


@router.post("/threads/{thread_id}/category")
def category(thread_id: str, body: CategoryBody, request: Request) -> dict:
    checked = _record_id(thread_id)
    return _run(request, lambda store, user: _full(MailExtras(store).set_category(checked, body.category), user.full_name))


@router.post("/categories")
def add_category(body: NameBody, request: Request) -> dict:
    return _run(request, lambda store, user: {"categories": MailExtras(store).add_category(body.name)})


@router.get("/templates")
def templates(request: Request) -> dict:
    return _run(request, lambda store, user: {"templates": MailExtras(store).templates()})


@router.post("/templates")
def save_template(body: TemplateBody, request: Request) -> dict:
    return _run(request, lambda store, user: {"templates": MailExtras(store).save_template(body.name, body.body)})


@router.delete("/templates/{template_id}")
def delete_template(template_id: str, request: Request) -> dict:
    checked = _record_id(template_id)
    return _run(request, lambda store, user: {"templates": MailExtras(store).delete_template(checked)})


@router.get("/tasks")
def open_tasks(request: Request) -> dict:
    return _run(request, lambda store, user: {"tasks": MailExtras(store).open_tasks()})


@router.post("/threads/{thread_id}/tasks")
def add_task(thread_id: str, body: TaskBody, request: Request) -> dict:
    checked = _record_id(thread_id)
    due, owner = _task_fields(body)
    return _run(request, lambda store, user: _full(MailExtras(store).add_task(checked, body.title, due, owner), user.full_name))


@router.post("/tasks/{task_id}/confirm")
def confirm_task(task_id: str, body: TaskBody, request: Request) -> dict:
    checked = _record_id(task_id)
    due, owner = _task_fields(body)
    return _run(request, lambda store, user: _full(MailExtras(store).confirm_task(checked, body.title, due, owner), user.full_name))


@router.post("/tasks/{task_id}/dismiss")
def dismiss_task(task_id: str, request: Request) -> dict:
    checked = _record_id(task_id)
    return _run(request, lambda store, user: _full(MailExtras(store).dismiss_task(checked), user.full_name))


@router.post("/tasks/{task_id}/complete")
def complete_task(task_id: str, request: Request) -> dict:
    checked = _record_id(task_id)
    return _run(request, lambda store, user: _full(MailExtras(store).complete_task(checked), user.full_name))


@router.post("/contacts/important")
def important(body: ImportantBody, request: Request) -> dict:
    return _run(request, lambda store, user: {"rechecked": store.set_important(body.email, body.important)})


@router.post("/threads/{thread_id}/simulate-reply")
def simulate_reply(thread_id: str, body: IncomingBody, request: Request) -> dict:
    """Pretend the contact answered. Only for sample accounts, so real mail is never faked."""
    checked = _record_id(thread_id)

    def act(store: MailStore, user) -> dict:
        if store.thread(checked)["account_provider"] != "sample":
            raise MailRejected("Simulated replies only work on sample accounts")
        return _full(store.receive(checked, body.body), user.full_name)

    return _run(request, act)


@router.post("/sample")
def sample(request: Request) -> dict:
    def add(store: MailStore, user) -> dict:
        added = store.add_sample(user.user_id, {"accounts": ACCOUNTS, "threads": THREADS})
        extras = MailExtras(store)
        extras.add_starters()
        extras.scan_everything()
        return {"added": added}

    return _run(request, add)


def _full(row: dict, sender: str = "") -> dict:
    draft = follow_up_draft(row["contact_name"], row["subject"], sender or "The team")
    reply = suggested_reply(row["contact_name"], row["subject"], row["priority"], sender or "The team")
    return _card(row) | {
        "messages": row["messages"],
        "notes": row["notes"],
        "events": row["events"],
        "tasks": row["tasks"],
        "follow_up_draft": draft,
        "reply_draft": reply,
    }


def _task_fields(body: TaskBody) -> tuple[datetime | None, str | None]:
    return (_instant(body.due_at) if body.due_at else None), (_record_id(body.owner_id) if body.owner_id else None)


def _days(value: int | None) -> int | None:
    if value is None:
        return None
    if not 1 <= value <= 90:
        raise HTTPException(status_code=400, detail="Follow-up must be between 1 and 90 days")
    return value


def _card(row: dict) -> dict:
    """One conversation as the dashboard shows it, with the next action spelled out."""
    row = dict(row)
    row["next_action"] = _next_action(row)
    return row


def _next_action(row: dict) -> str:
    if row["status"] == "resolved":
        return "Done. A new message will reopen it."
    if row["status"] == "snoozed":
        return "Snoozed until it is due."
    if row.get("overdue"):
        return "Follow up. The follow-up date has passed."
    if row["status"] == "waiting":
        return "Waiting for their reply."
    if row["needs_reply"]:
        return "Reply to " + (row["contact_name"] or row["contact_email"]) + "."
    return "Read, then resolve or snooze."


def _run(request: Request, action) -> dict:
    from northcrest_api.main import current_user, settings

    user = current_user(request)
    if user.role not in ROLES:
        raise HTTPException(
            status_code=403, detail=f"Email is for owners, dispatchers and the platform admin. You are signed in as {user.role.replace('_', ' ')}."
        )
    try:
        with tenant_connection(settings().database_url, user.tenant_id) as conn:
            result = action(MailStore(conn), user)
    except MailNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except MailRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PilotCapExceeded as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except GmailError as exc:
        raise HTTPException(status_code=409 if exc.reconnect else 502, detail=str(exc)) from exc
    payload = jsonable(result)
    if not isinstance(payload, dict):
        raise HTTPException(status_code=500, detail="Email returned an unexpected response")
    return payload


def _record_id(value: str) -> str:
    try:
        return str(UUID(value))
    except ValueError:
        raise HTTPException(status_code=404, detail="Not found") from None


def _instant(value: str) -> datetime:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(status_code=400, detail="Times must be ISO 8601") from None
