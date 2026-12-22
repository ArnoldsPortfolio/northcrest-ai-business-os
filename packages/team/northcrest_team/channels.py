"""Department channels and the threads hanging off a customer or a job."""

import re

from northcrest_sales.intake import clean_phone

from northcrest_team.avatars import member_avatar_url
from northcrest_team.errors import TeamConflict, TeamForbidden, TeamNotFound, TeamRejected
from northcrest_team.mentions import MentionParser, TeammateRef, department_for, handle_for
from northcrest_team.permissions import Action, StaffPolicy

DEPARTMENTS = (
    ("sales", "Sales"),
    ("dispatch", "Dispatch"),
    ("field", "Field"),
    ("billing", "Billing"),
)
DEPARTMENT_SLUGS = frozenset(slug for slug, _name in DEPARTMENTS)
_MISSING = {"channel": "That channel was not found.", "customer": "That customer was not found.", "job": "That job was not found."}
_PLACES = {"customer": "a customer", "job": "a job"}


def channel_slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.strip().casefold()).strip("-")[:32]


class TeamChannels:
    """Read and write one company's threads. The company id is already on the connection."""

    def __init__(self, store, sms, policy: StaffPolicy | None = None) -> None:
        self._store = store
        self._sms = sms
        self._policy = policy or StaffPolicy()
        self._parser = MentionParser()

    def list_channels(self, role: str) -> dict:
        self._policy.require(role, Action.READ_TEAM_THREADS)
        self._store.ensure_departments()
        return {"channels": [_channel(row) for row in self._store.channels()], "people": [_person(row) for row in self._store.people()]}

    def create_channel(self, role: str, user_id: str, name: str) -> dict:
        self._policy.require(role, Action.CREATE_TEAM_CHANNEL)
        self._store.ensure_departments()
        slug = channel_slug(name)
        if not slug:
            raise TeamRejected("Name the channel in letters or numbers.")
        if slug in DEPARTMENT_SLUGS:
            raise TeamConflict("That name is already a department channel.")
        created = self._store.insert_channel(slug, name.strip()[:40], user_id)
        if created is None:
            raise TeamConflict("A channel with that name already exists.")
        return _channel(created)

    def messages(self, role: str, entity_type: str, entity_id: str) -> dict:
        self._policy.require(role, Action.READ_TEAM_THREADS)
        self._known(entity_type, entity_id)
        thread = self._store.thread(entity_type, entity_id)
        rows = self._store.messages(str(thread["id"])) if thread else []
        return {"entity_type": entity_type, "entity_id": entity_id, "messages": [_message(row) for row in rows]}

    def post(self, role: str, author_id: str, author_name: str, entity_type: str, entity_id: str, body: str) -> dict:
        self._policy.require(role, Action.POST_TEAM_MESSAGE)
        text = _note(body)
        self._known(entity_type, entity_id)
        people = [_ref(row) for row in self._store.people()]
        mentioned = self._parser.mentioned_ids(text, people)
        thread = self._store.ensure_thread(entity_type, entity_id)
        outcomes = self._sms.notify(_targets(people, mentioned, author_id), author_name, self._place(entity_type, entity_id), text, self._store.texting())
        for outcome in outcomes:
            if outcome["status"] == "sent":
                self._store.upsert_route(outcome["phone"], outcome["user_id"], str(thread["id"]))
        saved = self._store.insert_message(str(thread["id"]), author_id, text, mentioned, "desk", _public_log(outcomes))
        return {"message": _message(saved, author_name)}

    def save_sms(self, role: str, actor_id: str, member_id: str, phone: str, enabled: bool) -> dict:
        if actor_id != member_id and role != "owner":
            raise TeamForbidden("Only an owner can change someone else's text fallback.")
        if self._store.member(member_id) is None:
            raise TeamNotFound("That teammate was not found.")
        cleaned = _phone(phone)
        if enabled and not cleaned:
            raise TeamRejected("Add a mobile number before turning on text fallback.")
        if cleaned and self._store.phone_in_use(cleaned, member_id):
            raise TeamConflict("That mobile number is already on another teammate.")
        self._store.save_sms(member_id, cleaned, enabled)
        self._store.drop_stale_routes(member_id, cleaned if enabled else "")
        return {"id": member_id, "phone": cleaned, "sms_fallback_enabled": bool(enabled and cleaned)}

    def _known(self, entity_type: str, entity_id: str) -> None:
        if entity_type not in _MISSING:
            raise TeamNotFound("That thread was not found.")
        self._store.ensure_departments()
        if not self._store.entity_exists(entity_type, entity_id):
            raise TeamNotFound(_MISSING[entity_type])

    def _place(self, entity_type: str, entity_id: str) -> str:
        if entity_type in _PLACES:
            return _PLACES[entity_type]
        channel = self._store.channel(entity_id)
        slug = channel["slug"] if channel else "channel"
        return f"#{slug}"


class TeamInboundSms:
    """A reply from a teammate's phone goes back on the thread they were last pinged on."""

    def __init__(self, store) -> None:
        self._store = store

    def accept(self, sender: str, body: str) -> bool:
        phone = clean_phone(sender)
        if not phone:
            return False
        route = self._store.route_for_phone(phone)
        if route is None:
            return False
        text = " ".join((body or "").split())[:1000] or "(blank message)"
        self._store.insert_message(str(route["thread_id"]), str(route["user_id"]), text, [], "sms", [])
        return True


def _note(body: str) -> str:
    text = " ".join((body or "").split())
    if not text:
        raise TeamRejected("Write a message first.")
    if len(text) > 2000:
        raise TeamRejected("Write a shorter note.")
    return text


def _phone(value: str) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    cleaned = clean_phone(raw)
    if not cleaned:
        raise TeamRejected("Enter a mobile number with an area code.")
    return cleaned


def _targets(people: list[TeammateRef], mentioned: list[str], author_id: str) -> list[TeammateRef]:
    wanted = set(mentioned)
    return [person for person in people if person.user_id in wanted and person.user_id != author_id and person.sms_fallback_enabled and person.phone]


def _public_log(outcomes: list[dict]) -> list[dict]:
    return [{"user_id": item["user_id"], "status": item["status"], "reason": item["reason"], "provider_id": item["provider_id"]} for item in outcomes]


def _ref(row: dict) -> TeammateRef:
    return TeammateRef(
        user_id=str(row["id"]),
        full_name=str(row["full_name"] or ""),
        email=str(row["email"] or ""),
        role=str(row["role"] or ""),
        department=department_for(str(row["role"] or "")),
        phone=str(row.get("phone") or ""),
        sms_fallback_enabled=bool(row.get("sms_fallback_enabled")),
    )


def _person(row: dict) -> dict:
    ref = _ref(row)
    return {
        "id": ref.user_id,
        "full_name": ref.full_name,
        "handle": handle_for(ref.email),
        "role": ref.role,
        "department": ref.department,
        "phone": ref.phone,
        "sms_fallback_enabled": ref.sms_fallback_enabled,
        "avatar_url": member_avatar_url(ref.user_id, row.get("avatar_updated_at")),
    }


def _channel(row: dict) -> dict:
    return {"id": str(row["id"]), "slug": row["slug"], "name": row["name"], "kind": row["kind"]}


def _message(row: dict, author_name: str | None = None) -> dict:
    author_id = str(row["author_user_id"])
    return {
        "id": str(row["id"]),
        "author_user_id": author_id,
        "author_name": author_name if author_name is not None else str(row.get("author_name") or ""),
        "body": row["body"],
        "mentioned_user_ids": [str(item) for item in row.get("mentioned_user_ids") or []],
        "source": row["source"],
        "sms": list(row.get("sms_log") or []),
        "created_at": row["created_at"],
        "avatar_url": member_avatar_url(author_id, row.get("avatar_updated_at")),
    }
