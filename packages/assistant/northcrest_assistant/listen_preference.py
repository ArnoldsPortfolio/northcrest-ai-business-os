"""Whether this staff user wants the assistant to listen when the desk opens. No tenant argument."""

from typing import Protocol

from northcrest_assistant.access import AssistantAccess
from northcrest_assistant.errors import AssistantForbidden


class ListenPreferenceStore(Protocol):
    def read(self, user_id: str) -> bool: ...

    def save(self, user_id: str, auto_activate: bool) -> bool: ...


class ListenPreferenceService:
    def __init__(self, store: ListenPreferenceStore, access: AssistantAccess | None = None) -> None:
        self._store = store
        self._access = access or AssistantAccess()

    def read(self, role: str, user_id: str) -> dict:
        self._require(role)
        return {"auto_activate": self._store.read(user_id)}

    def save(self, role: str, user_id: str, auto_activate: bool) -> dict:
        self._require(role)
        return {"auto_activate": self._store.save(user_id, bool(auto_activate))}

    def _require(self, role: str) -> None:
        detail = self._access.refusal(role)
        if detail is None:
            return
        raise AssistantForbidden(detail)
