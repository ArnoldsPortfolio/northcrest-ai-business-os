"""Business email dashboard HTTP. The tenant comes from the session cookie. Owners and dispatchers only."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from northcrest_db.mail_priority import follow_up_draft
from northcrest_db.mail_sample import ACCOUNTS, THREADS
from northcrest_db.mail_store import LISTS, MailNotFound, MailRejected, MailStore
from northcrest_db.session import tenant_connection
from pydantic import BaseModel

from northcrest_api.serialize import jsonable

router = APIRouter(prefix="/v1/mail", tags=["mail"])

ROLES = {"owner", "admin", "dispatcher"}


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


class IncomingBody(BaseModel):
    body: str


class AssignBody(BaseModel):
    user_id: str | None = None


class SnoozeBody(BaseModel):
    until: str


@router.get("/overview")
def overview(request: Request) -> dict:
    def build(store: MailStore, user) -> dict:
        counts = store.counts()
        facts = store.summary_facts()
        return {
            "counts": counts,
            "summary": _summary(facts, counts),
            "accounts": [{**account, "failed": bool(account["sync_error"])} for account in store.accounts()],
            "members": store.members(),
            "categories": store.categories(),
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


@router.get("/threads/{thread_id}")
def thread(thread_id: str, request: Request) -> dict:
    checked = _record_id(thread_id)
    return _run(request, lambda store, user: _full(store.thread(checked), user.full_name))


@router.post("/threads/{thread_id}/reply")
def reply(thread_id: str, body: ReplyBody, request: Request) -> dict:
    checked = _record_id(thread_id)
    return _run(request, lambda store, user: _full(store.reply(checked, user.user_id, body.body, _days(body.follow_up_days)), user.full_name))


@router.post("/threads/{thread_id}/assign")
def assign(thread_id: str, body: AssignBody, request: Request) -> dict:
    checked = _record_id(thread_id)
    owner = _record_id(body.user_id) if body.user_id else None
    return _run(request, lambda store, user: _full(store.assign(checked, owner), user.full_name))


@router.post("/threads/{thread_id}/snooze")
def snooze(thread_id: str, body: SnoozeBody, request: Request) -> dict:
    checked = _record_id(thread_id)
    until = _instant(body.until)
    return _run(request, lambda store, user: _full(store.snooze(checked, until), user.full_name))


@router.post("/threads/{thread_id}/resolve")
def resolve(thread_id: str, request: Request) -> dict:
    checked = _record_id(thread_id)
    return _run(request, lambda store, user: _full(store.resolve(checked), user.full_name))


@router.post("/threads/{thread_id}/reopen")
def reopen(thread_id: str, request: Request) -> dict:
    checked = _record_id(thread_id)
    return _run(request, lambda store, user: _full(store.reopen(checked), user.full_name))


@router.post("/threads/{thread_id}/priority")
def priority(thread_id: str, body: PriorityBody, request: Request) -> dict:
    checked = _record_id(thread_id)
    return _run(request, lambda store, user: _full(store.set_priority(checked, body.priority), user.full_name))


@router.post("/threads/{thread_id}/needs-reply")
def needs_reply(thread_id: str, body: NeedsReplyBody, request: Request) -> dict:
    checked = _record_id(thread_id)
    return _run(request, lambda store, user: _full(store.set_needs_reply(checked, body.needs_reply), user.full_name))


@router.post("/threads/{thread_id}/follow-up")
def follow_up(thread_id: str, body: FollowUpBody, request: Request) -> dict:
    checked = _record_id(thread_id)
    at = _instant(body.at) if body.at else None
    return _run(request, lambda store, user: _full(store.set_follow_up(checked, at), user.full_name))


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
    return _run(request, lambda store, user: {"added": store.add_sample(user.user_id, {"accounts": ACCOUNTS, "threads": THREADS})})


def _full(row: dict, sender: str = "") -> dict:
    draft = follow_up_draft(row["contact_name"], row["subject"], sender or "The team")
    return _card(row) | {"messages": row["messages"], "follow_up_draft": draft}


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


def _summary(facts: dict, counts: dict) -> list[dict]:
    """A short list. 'fact' lines come straight from the data. 'suggestion' lines are advice and need a person's decision."""
    items: list[dict] = []
    for row in facts["recent"]:
        items.append({"kind": "fact", "text": f"{row['priority'].capitalize()} in the last 24 hours: {row['subject']}", "thread_id": row["id"]})
    for row in facts["overdue"]:
        items.append({"kind": "fact", "text": f"Follow-up overdue: {row['subject']}", "thread_id": row["id"]})
    for row in facts["unassigned"]:
        items.append({"kind": "suggestion", "text": f"Assign an owner: {row['subject']}", "thread_id": row["id"]})
    if counts["needs_reply"] and not items:
        items.append({"kind": "suggestion", "text": f"{counts['needs_reply']} conversations are waiting for a reply.", "thread_id": None})
    return items[:8]


def _run(request: Request, action) -> dict:
    from northcrest_api.main import current_user, settings

    user = current_user(request)
    if user.role not in ROLES:
        raise HTTPException(status_code=403, detail="Email is for the owner and the dispatcher.")
    try:
        with tenant_connection(settings().database_url, user.tenant_id) as conn:
            result = action(MailStore(conn), user)
    except MailNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except MailRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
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
