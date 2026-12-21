"""Turn @mentions into teammate ids. No model, no database."""

import re
from dataclasses import dataclass

_TOKEN = re.compile(r"@([A-Za-z0-9][A-Za-z0-9._-]*)")
_DEPARTMENTS = frozenset({"sales", "dispatch", "field", "billing"})
_ROLES = {"owner": "owner", "admin": "admin", "dispatcher": "dispatcher", "technician": "technician", "tech": "technician"}
_ROLE_DEPARTMENT = {"technician": "field", "dispatcher": "dispatch", "admin": "sales", "owner": "billing"}


@dataclass(frozen=True)
class TeammateRef:
    user_id: str
    full_name: str
    email: str
    role: str
    department: str
    phone: str = ""
    sms_fallback_enabled: bool = False


def department_for(role: str) -> str:
    return _ROLE_DEPARTMENT.get(role, "")


def handle_for(email: str) -> str:
    return email.split("@", 1)[0].casefold()


class MentionParser:
    """Match @name, @handle, @role, and the four department words."""

    def mentioned_ids(self, body: str, people: list[TeammateRef]) -> list[str]:
        names = self._name_spans(body, people)
        found = names + self._token_spans(body, people, names)
        return _unique(user_id for _start, _end, ids in sorted(found) for user_id in ids)

    def _name_spans(self, body: str, people: list[TeammateRef]) -> list[tuple[int, int, list[str]]]:
        folded = body.casefold()
        spans: list[tuple[int, int, list[str]]] = []
        ranked = sorted(people, key=lambda person: len(person.full_name), reverse=True)
        for person in ranked:
            self._add_name(folded, person, spans)
        return spans

    def _add_name(self, folded: str, person: TeammateRef, spans: list[tuple[int, int, list[str]]]) -> None:
        name = person.full_name.strip()
        if len(name) < 3:
            return
        needle = "@" + name.casefold()
        start = 0
        while True:
            found = folded.find(needle, start)
            if found < 0:
                return
            end = found + len(needle)
            if _boundary(folded, end) and not _covered(spans, found):
                spans.append((found, end, [person.user_id]))
            start = found + len(needle)

    def _token_spans(self, body: str, people: list[TeammateRef], names: list[tuple[int, int, list[str]]]) -> list[tuple[int, int, list[str]]]:
        spans: list[tuple[int, int, list[str]]] = []
        for match in _TOKEN.finditer(body):
            if _covered(names, match.start()):
                continue
            ids = self._token_ids(match.group(1), people)
            if ids:
                spans.append((match.start(), match.end(), ids))
        return spans

    def _token_ids(self, token: str, people: list[TeammateRef]) -> list[str]:
        exact = _exact(token, people)
        if len(exact) == 1:
            return exact
        grouped = _group(token.casefold(), people)
        if grouped:
            return grouped
        return _first_name(token, people)


def _exact(token: str, people: list[TeammateRef]) -> list[str]:
    key = _key(token)
    handles = [person.user_id for person in people if _key(handle_for(person.email)) == key]
    if len(handles) == 1:
        return handles
    names = [person.user_id for person in people if _key(person.full_name) == key]
    if len(names) == 1:
        return names
    return []


def _group(token: str, people: list[TeammateRef]) -> list[str]:
    if token in _DEPARTMENTS:
        return [person.user_id for person in people if person.department == token]
    role = _ROLES.get(token)
    if role is None:
        return []
    return [person.user_id for person in people if person.role == role]


def _first_name(token: str, people: list[TeammateRef]) -> list[str]:
    key = _key(token)
    found = [person.user_id for person in people if person.full_name.split() and _key(person.full_name.split()[0]) == key]
    if len(found) == 1:
        return found
    return []


def _key(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.casefold())


def _boundary(text: str, index: int) -> bool:
    if index >= len(text):
        return True
    return not text[index].isalnum()


def _covered(spans: list[tuple[int, int, list[str]]], start: int) -> bool:
    return any(opening <= start < closing for opening, closing, _ids in spans)


def _unique(ids) -> list[str]:
    ordered: list[str] = []
    seen: set[str] = set()
    for user_id in ids:
        if user_id in seen:
            continue
        seen.add(user_id)
        ordered.append(user_id)
    return ordered
