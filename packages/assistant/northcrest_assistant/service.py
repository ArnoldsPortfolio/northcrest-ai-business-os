"""Personal Assistant Agent application service. One method per desk action."""

from datetime import datetime, timedelta, timezone

from northcrest_assistant.access import AssistantAccess
from northcrest_assistant.agent_catalog import PERSONAL_KEY, AgentCatalog, AgentSpec
from northcrest_assistant.context import ContextBuilder
from northcrest_assistant.errors import AssistantForbidden, AssistantNotFound, AssistantRejected
from northcrest_assistant.graph import AssistantGraph
from northcrest_assistant.ports import SuggestionStorePort, ThreadStorePort
from northcrest_assistant.schemas import NewMessage, NewThread, ThreadRecord
from northcrest_assistant.suggestions.present import SuggestionPresenter

_NAME = "Personal Assistant Agent"
_CHANNELS = frozenset({"text", "voice"})
_MODALITIES = frozenset({"text", "voice"})
_HISTORY_LIMIT = 50
_TITLE_LIMIT = 80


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
        legacy_graph: bool = False,
        fleet=None,
        access: AssistantAccess | None = None,
        catalog: AgentCatalog | None = None,
        departments=None,
    ) -> None:
        self._graph = graph
        self._threads = threads
        self._suggestions = suggestions
        self._mode = mode
        self._model_name = model_name
        self._voice_mode = voice_mode
        self._legacy_graph = legacy_graph
        self._fleet = fleet
        self._access = access or AssistantAccess()
        self._catalog = catalog or AgentCatalog()
        self._departments = departments or _EmptyDepartments()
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
            "brain": "legacy" if self._legacy_graph else "harness",
        }

    def list_threads(self, role: str, user_id: str, agent_key: str | None = None) -> dict:
        self._require(role)
        rows = self._threads.list_threads(user_id, _HISTORY_LIMIT, agent_key)
        return {"items": [self._thread(row) for row in rows]}

    def open_thread(self, role: str, user_id: str, channel: str, agent_key: str | None = None) -> dict:
        self._require(role)
        if channel not in _CHANNELS:
            raise AssistantRejected("Channel must be text or voice")
        spec = self._known(agent_key)
        self._require_enabled(spec)
        created = self._threads.create_thread(NewThread(owner_user_id=user_id, channel=channel, agent_key=spec.key))
        return self._thread(created)

    def agents(self, role: str) -> dict:
        self._require(role)
        return self._catalog.public(self._departments.enabled())

    def save_departments(self, role: str, keys: list[str]) -> dict:
        self._require(role)
        allowed = set(self._catalog.department_keys())
        chosen = tuple(dict.fromkeys(keys))
        if any(key not in allowed for key in chosen):
            raise AssistantRejected("Unknown department")
        enabled = self._departments.replace(chosen)
        return self._catalog.public(enabled)

    def profile(self, role: str, user_id: str, agent_key: str) -> dict:
        self._require(role)
        spec = self._known(agent_key)
        enabled = spec.enabled_for(self._departments.enabled())
        recent = self._threads.recent_for_agent(user_id, spec.key, 5) if enabled else []
        threads = self._threads.list_threads(user_id, 1, spec.key) if enabled else []
        last = threads[0].updated_at if threads else None
        current = self._presenter.many(self._suggestions.open_suggestions(5)) if spec.key == PERSONAL_KEY and enabled else []
        return {
            "agent": self._catalog.describe(spec, enabled),
            "status": self._status(enabled, last),
            "health": {"last_run_at": last.isoformat() if last else None, "error_rate": None, "latency_ms": None, "recent_errors": []},
            "tasks": {"current": current, "recent": [_turn(row) for row in recent]},
            "permissions": "Read only. Owner and dispatcher.",
            "voice": spec.voice,
        }

    def rename_thread(self, role: str, user_id: str, thread_id: str, title: str) -> dict:
        self._require(role)
        renamed = self._threads.rename_thread(thread_id, user_id, self._title(title))
        if renamed is None:
            raise AssistantNotFound()
        return self._thread(renamed)

    def delete_thread(self, role: str, user_id: str, thread_id: str) -> dict:
        self._require(role)
        if not self._threads.delete_thread(thread_id, user_id):
            raise AssistantNotFound()
        return {"deleted": True}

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
        row = self._require_thread(user_id, thread_id)
        spec = self._known(row.agent_key)
        self._require_enabled(spec)
        cleaned = self._checked_text(text)
        if modality not in _MODALITIES:
            raise AssistantRejected("Modality must be text or voice")
        if not self._legacy_graph and spec.key == PERSONAL_KEY:
            return self._harness_send(thread_id, user_id, cleaned, modality, role, session_tenant_id)
        final = self._graph.invoke(self._state(thread_id, user_id, cleaned, modality, role, session_tenant_id, spec.key))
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

    def _harness_send(self, thread_id: str, user_id: str, text: str, modality: str, role: str, session_tenant_id: str) -> dict:
        from northcrest_harness.assistant_turn import run_assistant
        from northcrest_harness.session import StaffSession

        self._threads.append_message(NewMessage(thread_id, "owner", modality, text))  # type: ignore[arg-type]
        result = run_assistant(
            {"text": text},
            StaffSession(session_tenant_id or "session", role, user_id),
            _DeskModel(),
            {"fleet_counts": _FleetCounts()},
        )
        body = str(result.output.get("reply") or "")
        amount = self._waiting_quote()
        if amount:
            body = f"{body} Quote waiting: {amount}."
        saved = self._threads.append_message(NewMessage(thread_id, "assistant", modality, body, model="harness"))  # type: ignore[arg-type]
        proposed = self._propose(thread_id)
        return {
            "reply": self._message(saved),
            "suggestions": proposed,
            "memories_proposed": [],
            "mode": self._mode,
            "chunks": _chunks(body),
            "brain": "harness",
        }

    def _waiting_quote(self) -> str:
        if self._fleet is None:
            return ""
        for row in self._fleet.list_records("quotes", 20):
            waiting = row.get("needs_review") or row.get("status") == "needs_review"
            if waiting and row.get("total_amount"):
                return str(row.get("total_amount"))
        return ""

    def _propose(self, thread_id: str) -> list:
        from northcrest_assistant.nodes.propose_next import ProposeNext
        from northcrest_assistant.suggestions.chat_steps import ChatNextSteps

        view = {}
        if self._fleet is not None:
            view = {
                "quotes": self._fleet.list_records("quotes", 20),
                "invoices": self._fleet.list_records("invoices", 20),
                "escalations": self._fleet.list_records("escalations", 20),
                "leads": self._fleet.list_records("leads", 20),
            }
        return ProposeNext(ChatNextSteps(), self._suggestions).run({"fleet": view, "thread_id": thread_id})["suggestions"]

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

    def _title(self, title: str) -> str:
        cleaned = (title or "").strip()
        if not cleaned:
            raise AssistantRejected("A chat title is required")
        if len(cleaned) > _TITLE_LIMIT:
            raise AssistantRejected("A chat title can be at most 80 characters")
        return cleaned

    def _checked_text(self, text: str) -> str:
        cleaned = self._builder.owner_message(text or "")
        if not cleaned:
            raise AssistantRejected("Message text is required")
        return cleaned

    def _known(self, agent_key: str | None) -> AgentSpec:
        try:
            return self._catalog.get(agent_key)
        except KeyError:
            raise AssistantRejected("Unknown agent") from None

    def _require_enabled(self, spec: AgentSpec) -> None:
        if spec.enabled_for(self._departments.enabled()):
            return
        raise AssistantForbidden("That department agent is turned off")

    def _status(self, enabled: bool, last: datetime | None) -> str:
        if not enabled:
            return "disabled"
        if last is None:
            return "idle"
        recent = datetime.now(timezone.utc) - timedelta(minutes=15)
        if last.tzinfo is None:
            last = last.replace(tzinfo=timezone.utc)
        if last >= recent:
            return "active"
        return "idle"

    def _state(
        self,
        thread_id: str,
        user_id: str,
        text: str,
        modality: str,
        role: str,
        session_tenant_id: str,
        agent_key: str,
    ) -> dict:
        return {
            "thread_id": thread_id,
            "owner_user_id": user_id,
            "user_text": text,
            "modality": modality,
            "role": role,
            "session_tenant_id": session_tenant_id,
            "agent_key": agent_key,
            "tool_call_count": 0,
            "tool_results": [],
            "pending": [],
            "input_tokens": 0,
            "output_tokens": 0,
        }

    def _thread(self, row: ThreadRecord) -> dict:
        updated = row.updated_at.isoformat() if row.updated_at else None
        return {"id": row.id, "title": row.title, "channel": row.channel, "updated_at": updated, "agent_key": row.agent_key}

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


def _turn(row: dict) -> dict:
    created = row.get("created_at")
    stamp = created.isoformat() if hasattr(created, "isoformat") else created
    return {"id": str(row.get("id") or ""), "body": row.get("body") or "", "created_at": stamp}


class _DeskModel:
    def next_action(self, message: str, observations: tuple[str, ...]) -> dict:
        if not observations:
            return {"type": "tool", "name": "fleet_counts", "arguments": {}}
        return {"type": "final", "text": f"Mock reply. You said: {message}"}


class _FleetCounts:
    def read(self, _arguments: dict) -> str:
        return "desk"


def _chunks(body: str) -> list[str]:
    size = 24
    if not body:
        return []
    return [body[index : index + size] for index in range(0, len(body), size)]


class _EmptyDepartments:
    def enabled(self) -> frozenset[str]:
        return frozenset()

    def replace(self, keys: tuple[str, ...]) -> frozenset[str]:
        return frozenset(keys)
