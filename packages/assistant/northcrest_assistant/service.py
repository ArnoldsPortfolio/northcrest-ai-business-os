"""Personal Assistant Agent application service. One method per desk action."""

from northcrest_assistant.access import AssistantAccess
from northcrest_assistant.context import ContextBuilder
from northcrest_assistant.errors import AssistantForbidden, AssistantNotFound, AssistantRejected
from northcrest_assistant.graph import AssistantGraph
from northcrest_assistant.ports import SuggestionStorePort, ThreadStorePort
from northcrest_assistant.schemas import NewThread, ThreadRecord
from northcrest_assistant.suggestions.present import SuggestionPresenter

_NAME = "Personal Assistant Agent"
_CHANNELS = frozenset({"text", "voice"})
_MODALITIES = frozenset({"text", "voice"})


class AssistantService:
    def __init__(
        self,
        *,
        graph: AssistantGraph,
        threads: ThreadStorePort,
        suggestions: SuggestionStorePort,
        mode: str,
        model_name: str,
        voice_mode: str,
        access: AssistantAccess | None = None,
    ) -> None:
        self._graph = graph
        self._threads = threads
        self._suggestions = suggestions
        self._mode = mode
        self._model_name = model_name
        self._voice_mode = voice_mode
        self._access = access or AssistantAccess()
        self._builder = ContextBuilder()
        self._presenter = SuggestionPresenter()

    def status(self, role: str) -> dict:
        self._require(role)
        open_rows = self._suggestions.open_suggestions(50)
        return {
            "mode": self._mode,
            "model": self._model_name,
            "voice_mode": self._voice_mode,
            "open_suggestion_count": len(open_rows),
            "assistant_name": _NAME,
        }

    def list_threads(self, role: str, user_id: str) -> dict:
        self._require(role)
        rows = self._threads.list_threads(user_id, 20)
        return {"items": [self._thread(row) for row in rows]}

    def open_thread(self, role: str, user_id: str, channel: str) -> dict:
        self._require(role)
        if channel not in _CHANNELS:
            raise AssistantRejected("Channel must be text or voice")
        created = self._threads.create_thread(NewThread(owner_user_id=user_id, channel=channel))
        return self._thread(created)

    def thread(self, role: str, user_id: str, thread_id: str) -> dict:
        self._require(role)
        row = self._require_thread(user_id, thread_id)
        messages = self._threads.list_messages(thread_id, 100)
        return {"thread": self._thread(row), "messages": [self._message(item) for item in messages]}

    def suggestions(self, role: str) -> dict:
        self._require(role)
        return {"items": self._presenter.many(self._suggestions.open_suggestions(20))}

    def send(self, role: str, user_id: str, thread_id: str, text: str, modality: str, session_tenant_id: str = "") -> dict:
        self._require(role)
        self._require_thread(user_id, thread_id)
        cleaned = self._checked_text(text)
        if modality not in _MODALITIES:
            raise AssistantRejected("Modality must be text or voice")
        final = self._graph.invoke(self._state(thread_id, user_id, cleaned, modality, role, session_tenant_id))
        saved = final.get("saved_reply") or {}
        reply = self._message(saved) if saved else self._unsaved_reply(final)
        return {
            "reply": reply,
            "suggestions": list(final.get("suggestions") or []),
            "memories_proposed": [],
            "mode": self._mode,
            "policy_version": final.get("policy_version"),
            "trace": list(final.get("verifier_trace") or []),
        }

    def _require(self, role: str) -> None:
        detail = self._access.refusal(role)
        if detail is None:
            return
        raise AssistantForbidden(detail)

    def _require_thread(self, user_id: str, thread_id: str) -> ThreadRecord:
        row = self._threads.get_thread(thread_id, user_id)
        if row is None:
            raise AssistantNotFound()
        return row

    def _checked_text(self, text: str) -> str:
        cleaned = self._builder.owner_message(text or "")
        if not cleaned:
            raise AssistantRejected("Message text is required")
        return cleaned

    def _state(self, thread_id: str, user_id: str, text: str, modality: str, role: str, session_tenant_id: str = "") -> dict:
        return {
            "thread_id": thread_id,
            "owner_user_id": user_id,
            "user_text": text,
            "modality": modality,
            "role": role,
            "session_tenant_id": session_tenant_id,
            "tool_call_count": 0,
            "tool_results": [],
            "pending": [],
            "input_tokens": 0,
            "output_tokens": 0,
        }

    def _thread(self, row: ThreadRecord) -> dict:
        updated = row.updated_at.isoformat() if row.updated_at else None
        return {"id": row.id, "title": row.title, "channel": row.channel, "updated_at": updated}

    def _message(self, row: dict) -> dict:
        return {
            "id": str(row.get("id") or ""),
            "role": row.get("role"),
            "modality": row.get("modality") or "text",
            "body": row.get("body") or "",
            "model": row.get("model"),
        }

    def _unsaved_reply(self, final: dict) -> dict:
        return {
            "id": "",
            "role": "assistant",
            "modality": "text",
            "body": final.get("reply_text") or "",
            "model": final.get("model") or self._mode,
        }
