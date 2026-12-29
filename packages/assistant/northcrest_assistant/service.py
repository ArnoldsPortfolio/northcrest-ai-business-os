"""Personal Assistant Agent application service. One method per desk action."""

import logging
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from northcrest_core.voice_minutes import VoiceMinutes
from northcrest_harness.errors import HarnessBlocked

from northcrest_assistant import actions, calendar_intake, desk_intake, lead_intake
from northcrest_assistant.access import AssistantAccess
from northcrest_assistant.action_service import present_action
from northcrest_assistant.agent_catalog import PERSONAL_KEY, AgentCatalog, AgentSpec
from northcrest_assistant.agent_replies import merge_draft, offline_reply, outbound_draft, system_for
from northcrest_assistant.approval_gate import hold_for_approval
from northcrest_assistant.attachments import model_input
from northcrest_assistant.clock import SystemClock
from northcrest_assistant.context import ContextBuilder
from northcrest_assistant.errors import AssistantForbidden, AssistantNotFound, AssistantRejected
from northcrest_assistant.graph import AssistantGraph
from northcrest_assistant.intent import asks_confirm, is_no, is_yes
from northcrest_assistant.live_turn import VOICE_UNAVAILABLE, LiveTurn, TokenSource
from northcrest_assistant.permissions import CONFIRM_FIRST, can_save, role_note
from northcrest_assistant.personality import prompt_note
from northcrest_assistant.ports import SuggestionStorePort, ThreadStorePort
from northcrest_assistant.schemas import NewThread, ThreadRecord
from northcrest_assistant.suggestions.present import SuggestionPresenter
from northcrest_assistant.suggestions.topics import recent_text
from northcrest_assistant.tool_loop import ToolLoop
from northcrest_assistant.tools import ToolRunner
from northcrest_assistant.write_tools import build_write_tools, rules_for

_NAME = "Personal Assistant Agent"
_CHANNELS = frozenset({"text", "voice"})
_MODALITIES = frozenset({"text", "voice"})
_HISTORY_LIMIT = 50
_TITLE_LIMIT = 80
_ACTION_WAIT_SECONDS = 20
logger = logging.getLogger("northcrest.assistant")


REPEAT_MINUTES = 10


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
        tokens: TokenSource | None = None,
        speech_key: str = "",
        hearing=None,
        access: AssistantAccess | None = None,
        catalog: AgentCatalog | None = None,
        departments=None,
        personalities=None,
        action_store=None,
        action_runner=None,
        lead_writer=None,
        calendar_writer=None,
        desk_writer=None,
        action_log=None,
        mail=None,
        home=None,
        automation=None,
        pilot=None,
        attachments=None,
        approval_rules=None,
    ) -> None:
        self._approval_rules = approval_rules
        self._attachments = attachments
        self._graph = graph
        self._threads = threads
        self._suggestions = suggestions
        self._mode = mode
        self._model_name = model_name
        self._voice_mode = voice_mode
        self._legacy_graph = legacy_graph
        self._fleet = fleet
        self._tokens = tokens
        self._speech_key = speech_key
        self._hearing = hearing
        self._last_live: LiveTurn | None = None
        self._pending_draft: dict | None = None
        self._access = access or AssistantAccess()
        self._catalog = catalog or AgentCatalog()
        self._departments = departments or _EmptyDepartments()
        self._personalities = personalities
        self._action_store = action_store
        self._action_runner = action_runner
        self._lead_writer = lead_writer
        self._calendar_writer = calendar_writer
        self._desk_writer = desk_writer
        self._action_log = action_log
        self._mail = mail
        self._home = home
        self._automation = automation
        self._pilot = pilot
        self._last_actions: list[dict] = []
        self._last_confirm: dict | None = None
        self._invoice_confirmed = False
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
        self._require_pilot()
        row = self._require_thread(user_id, thread_id)
        spec = self._known(row.agent_key)
        self._require_enabled(spec)
        cleaned = self._checked_text(text)
        if modality not in _MODALITIES:
            raise AssistantRejected("Modality must be text or voice")
        if not self._legacy_graph and spec.key == PERSONAL_KEY:
            return self._collect_live(role, user_id, thread_id, cleaned, modality)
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

    def iter_live(
        self,
        role: str,
        user_id: str,
        thread_id: str,
        text: str,
        modality: str,
        edit_message_id: str | None = None,
        files: list[dict] | None = None,
    ) -> Iterator[str | dict]:
        self._require(role)
        self._require_pilot()
        row = self._require_thread(user_id, thread_id)
        spec = self._known(row.agent_key)
        self._require_enabled(spec)
        if self._legacy_graph:
            raise AssistantRejected("This thread does not stream on the harness")
        cleaned = self._checked_text(text)
        if modality not in _MODALITIES:
            raise AssistantRejected("Modality must be text or voice")
        if edit_message_id and not self._threads.truncate_from(thread_id, edit_message_id):
            raise AssistantNotFound()
        history = self._history(thread_id)
        fleet = self._desk_rows()
        offline = offline_reply(spec, cleaned, fleet)
        self._pending_draft = outbound_draft(cleaned)
        self._last_actions = []
        self._last_confirm = None
        self._invoice_confirmed = self._settle_invoice(role, user_id, thread_id, cleaned)
        proposal = self._start_proposal(role, user_id, history, cleaned)
        begin = getattr(self._tokens, "begin_turn", None)
        if begin is not None:
            begin(thread_id)
        turn = LiveTurn(self._threads, self._tokens, self._propose, self._tool_loop(role, user_id, thread_id, spec.key))
        try:
            yield from turn.play(
                thread_id,
                cleaned,
                modality,
                self._history_with_files(thread_id, history),
                "",
                self._live_system(spec) + self._write_rules(role, user_id, spec.key) + self._invoice_note(cleaned),
                offline,
                model_input(files or []),
            )
        except HarnessBlocked as exc:
            raise AssistantRejected(str(exc)) from exc
        saved_body = str((turn.saved or {}).get("body") or "")
        self._pending_draft = merge_draft(self._pending_draft, saved_body)
        self._last_actions = self._finish_proposal(proposal, thread_id, user_id)
        self._finish_invoice(role, user_id, thread_id, turn)
        pending = getattr(getattr(turn, "_loop", None), "pending_confirm", None)
        if pending:
            self._last_confirm = {"needed": True, "prompt": saved_body, "kind": "invoice"}
        elif asks_confirm(saved_body):
            self._last_confirm = {"needed": True, "prompt": saved_body, "kind": "reply"}
        self._last_live = turn

    def _settle_invoice(self, role: str, user_id: str, thread_id: str, text: str) -> bool:
        """Yes saves a waiting draft invoice. No drops it. Other messages leave it waiting."""
        log = self._action_log
        if log is None or not hasattr(log, "awaiting_invoice"):
            return False
        pending = log.awaiting_invoice(thread_id)
        if not pending:
            return False
        if is_no(text):
            log.close_awaiting(str(pending["id"]), "canceled", {"note": "The owner said no. Nothing was saved."})
            return False
        if not is_yes(text):
            return False
        _ = role, user_id
        return True

    def _finish_invoice(self, role: str, user_id: str, thread_id: str, turn: LiveTurn) -> None:
        """If Yes arrived and the model did not save the waiting draft, save it now."""
        if not self._invoice_confirmed or self._action_log is None or self._desk_writer is None:
            return
        if not can_save("create_invoice", role):
            return
        pending = self._action_log.awaiting_invoice(thread_id) if hasattr(self._action_log, "awaiting_invoice") else None
        if not pending:
            return
        ran = list(getattr(getattr(turn, "_loop", None), "ran", []) or [])
        saved_now = any(
            row.get("tool") == "create_invoice" and row.get("state") == "done" and "pending_confirmation" not in str(row.get("result") or "") for row in ran
        )
        if saved_now:
            self._action_log.close_awaiting(str(pending["id"]), "completed", {"note": "Saved after the owner said Yes."})
            return
        args = pending.get("args") or {}
        if isinstance(args, str):
            import json

            args = json.loads(args)
        fields, reason = desk_intake.clean_invoice(args if isinstance(args, dict) else {})
        if reason:
            self._action_log.close_awaiting(str(pending["id"]), "failed", {"note": reason})
            return
        saved = self._desk_writer.create_invoice(fields)
        self._action_log.close_awaiting(str(pending["id"]), "completed", saved if isinstance(saved, dict) else {"saved": True})
        _ = user_id

    def _write_tools(self, role: str, user_id: str, agent_key: str = "") -> list:
        """Save tools this role may use from chat, matching the same StaffPolicy limits as the rest of the desk."""
        if self._fleet is None or not hasattr(self._tokens, "stream_with_tools"):
            return []
        tools = build_write_tools(self._lead_writer, self._calendar_writer, self._desk_writer, user_id, self._mail, self._home, self._automation)
        allowed = self._write_allowlist(agent_key)
        return [tool for tool in tools if can_save(tool.spec.name, role) and (allowed is None or tool.spec.name in allowed)]

    def _write_allowlist(self, agent_key: str) -> tuple[str, ...] | None:
        """An agent built on the Personal Assistant may save only what its entry allows. The role limits still apply on top."""
        try:
            return self._catalog.get(agent_key or None).write_tools
        except KeyError:
            return None

    def _audit_sink(self, thread_id: str, agent_key: str, user_id: str):
        log = self._action_log
        if log is None:
            return None
        return lambda entry: log.record({**entry, "thread_id": thread_id, "agent_key": agent_key, "actor": user_id})

    def _tool_loop(self, role: str = "owner", user_id: str = "", thread_id: str = "", agent_key: str = ""):
        if self._fleet is None or not hasattr(self._tokens, "stream_with_tools"):
            return None
        audit = self._audit_sink(thread_id, agent_key, user_id)
        earlier = (lambda key: self._action_log.completed_since(key, REPEAT_MINUTES)) if self._action_log is not None else None
        return ToolLoop(
            ToolRunner(self._fleet, SystemClock()),
            self._tokens,
            self._write_tools(role, user_id, agent_key),
            audit,
            role,
            earlier,
            self._invoice_confirmed,
            self._approval_gate(user_id, thread_id),
        )  # type: ignore[arg-type]

    def _approval_gate(self, user_id: str, thread_id: str):
        """Parks a planned action that needs a person's yes. Returns None to let it run now."""
        if self._action_store is None or self._approval_rules is None:
            return None
        return lambda name, arguments: hold_for_approval(self._action_store, self._approval_rules, name, arguments, user_id, thread_id)

    def _write_rules(self, role: str, user_id: str, agent_key: str = "") -> str:
        """The chat rules for the save tools this role can use, plus the clock the calendar needs."""
        tools = self._write_tools(role, user_id, agent_key)
        writer = self._calendar_writer or self._desk_writer
        zone_line = calendar_intake.now_line(writer.zone()) if tools and writer is not None else ""
        return rules_for(tools, zone_line) + role_note(role, self._write_allowlist(agent_key))

    def _invoice_note(self, text: str) -> str:
        if self._invoice_confirmed:
            return (
                " The owner said Yes to the waiting draft invoice. Call create_invoice now with the same details. "
                "Say it is saved only after the tool returns saved true."
            )
        if is_no(text):
            return " If a draft invoice was waiting, the owner said No. Nothing was saved."
        return ""

    def _start_proposal(self, role: str, user_id: str, history: list[dict[str, str]], text: str):
        """Ask the model for actions while the reply streams, so the owner waits for neither."""
        if role != "owner" or self._tokens is None or self._action_store is None or not actions.wants_action(text):
            return None
        if lead_intake.in_lead_talk(history, text):
            return None  # a lead is added by the lead tool, not by a confirm card
        now = datetime.now(timezone.utc)
        agenda = self._action_store.agenda(now, now + timedelta(days=7)) if actions.wants_agenda(text) else []
        messages = actions.build_messages(history, text, now, agenda)
        tokens = self._tokens
        pool = ThreadPoolExecutor(max_workers=1)
        future = pool.submit(lambda: "".join(tokens.stream(messages)))
        pool.shutdown(wait=False)
        return future, now

    def _finish_proposal(self, proposal, thread_id: str, user_id: str) -> list[dict]:
        if proposal is None or self._action_store is None:
            return []
        future, now = proposal
        try:
            proposed = actions.parse(future.result(timeout=_ACTION_WAIT_SECONDS), now)
        except Exception:
            logger.exception("action proposal failed")
            return []
        # A meeting is put on the calendar by the chat tool, so a second, card-based copy is never offered.
        skip = {"create_meeting"} if self._calendar_writer is not None and hasattr(self._tokens, "stream_with_tools") else set()
        return [self._place(thread_id, user_id, item) for item in proposed if item["kind"] not in skip]

    def _place(self, thread_id: str, user_id: str, item: dict) -> dict:
        """Asking for it is the approval, so it runs now. Only a kind in CONFIRM_FIRST waits for a tap."""
        row = self._action_store.insert(thread_id, item["kind"], item["args"], actions.summary(item["kind"], item["args"]), user_id)
        if self._action_runner is None or item["kind"] in CONFIRM_FIRST:
            return present_action(row)
        return self._action_runner.confirm("owner", user_id, str(row["id"]))

    def _collect_live(self, role: str, user_id: str, thread_id: str, text: str, modality: str) -> dict:
        deltas = [item for item in self.iter_live(role, user_id, thread_id, text, modality) if isinstance(item, str)]
        turn = self._last_live
        saved = turn.saved if turn is not None else {}
        suggestions = turn.suggestions if turn is not None else []
        return {
            "reply": self._message(saved),
            "suggestions": suggestions,
            "memories_proposed": [],
            "mode": self._mode,
            "chunks": deltas,
            "brain": "harness",
            "actions": self._last_actions,
        }

    @property
    def legacy_graph(self) -> bool:
        return self._legacy_graph

    def live_payload(self) -> dict:
        turn = self._last_live
        saved = turn.saved if turn is not None else {}
        suggestions = turn.suggestions if turn is not None else []
        payload = {"reply": self._message(saved), "suggestions": suggestions}
        owner = turn.owner_saved.get("id") if turn is not None else None
        if owner:
            payload["owner_message_id"] = str(owner)
        if self._pending_draft:
            payload["outbound_draft"] = self._pending_draft
        if self._last_actions:
            payload["actions"] = self._last_actions
        if self._last_confirm:
            payload["confirmation"] = self._last_confirm
        return payload

    def voice_session(self, role: str, user_id: str, thread_id: str, audio: bytes) -> dict:
        self._require(role)
        self._require_thread(user_id, thread_id)
        self._require_voice()
        if self._hearing is None and (not self._speech_key or not audio):
            logger.warning("voice session unavailable key=%s audio=%s", bool(self._speech_key), bool(audio))
            return {"available": False, "message": VOICE_UNAVAILABLE, "transcript": []}
        started = time.monotonic()
        heard = self._hear(audio)
        if heard is None:
            return {"available": False, "message": VOICE_UNAVAILABLE, "transcript": []}
        reply = "".join(item for item in self.iter_live(role, user_id, thread_id, heard, "voice") if isinstance(item, str))
        self._record_voice_elapsed(started)
        return {
            "available": True,
            "message": "",
            "transcript": [{"role": "owner", "text": heard}, {"role": "assistant", "text": reply}],
        }

    def _hear(self, audio: bytes) -> str | None:
        from northcrest_harness.speech import speech_ports

        try:
            port = self._hearing if self._hearing is not None else speech_ports(self._speech_key)[0]
            heard = port.transcribe(audio)
        except Exception:
            logger.exception("elevenlabs session failed")
            return None
        text = (heard.text or "").strip()
        if not text or heard.mocked:
            logger.warning("elevenlabs returned no usable transcript")
            return None
        return text

    def _history(self, thread_id: str) -> list[dict[str, str]]:
        rows = self._threads.list_messages(thread_id, _HISTORY_LIMIT)
        history = []
        for row in rows:
            role = "assistant" if row.get("role") == "assistant" else "user"
            body = str(row.get("body") or "")
            if body:
                history.append({"role": role, "content": body})
        return history

    def _history_with_files(self, thread_id: str, history: list[dict[str, str]]) -> list[dict]:
        """The chat so far, with what earlier files said. Only the newest photos are shown again."""
        files = self._attachments.history(thread_id) if self._attachments is not None else []
        if not files:
            return history
        by_message: dict[str, list[dict]] = {}
        for item in files:
            by_message.setdefault(item["message_id"], []).append(item)
        rows = [row for row in self._threads.list_messages(thread_id, _HISTORY_LIMIT) if row.get("body")]
        shown = next((str(row.get("id")) for row in reversed(rows) if _has_photo(by_message.get(str(row.get("id")), []))), "")
        return [_with_files(row, by_message.get(str(row.get("id")), []), str(row.get("id")) == shown) for row in rows]

    def _propose(self, thread_id: str) -> list:
        context = recent_text(self._history(thread_id))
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
        return ProposeNext(ChatNextSteps(), self._suggestions).run({"fleet": view, "thread_id": thread_id, "context": context})["suggestions"]

    def _live_system(self, spec: AgentSpec) -> str:
        note = self._personality_note(spec.key)
        if self._fleet is None:
            return system_for(spec, note)
        from northcrest_assistant.nodes.load_context import LoadContext

        loader = LoadContext(
            self._threads,
            self._fleet,
            self._builder,
            catalog=self._catalog,
            personalities=self._personalities,
        )
        rows = loader.records_for(spec.key, spec.tool_names, spec.name)
        inherits = spec.base == PERSONAL_KEY
        return self._builder.for_agent(spec.persona, rows, spec.key == PERSONAL_KEY or inherits, personality=note, specialty=spec.persona if inherits else "")

    def _desk_rows(self) -> dict:
        if self._fleet is None:
            return {}
        return {
            "activity": self._fleet.activity(8),
            "quotes": self._fleet.list_records("quotes", 5),
            "leads": self._fleet.list_records("leads", 5),
            "appointments": self._fleet.list_records("appointments", 5),
            "escalations": self._fleet.list_records("escalations", 5),
        }

    def _personality_note(self, agent_key: str) -> str:
        if self._personalities is None:
            return ""
        return prompt_note(self._personalities.effective(agent_key))

    def _require(self, role: str) -> None:
        detail = self._access.refusal(role)
        if detail is None:
            return
        raise AssistantForbidden(detail)

    def _require_pilot(self) -> None:
        if self._pilot is None:
            return
        self._pilot.require_tokens()

    def _require_voice(self) -> None:
        if self._pilot is None:
            return
        self._pilot.require_voice()

    def _record_voice_elapsed(self, started: float) -> None:
        if self._pilot is None:
            return
        elapsed = max(0, int(time.monotonic() - started))
        self._pilot.record_voice_minutes(max(1, VoiceMinutes().billed(elapsed)))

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


class _EmptyDepartments:
    def enabled(self) -> frozenset[str]:
        return frozenset()

    def replace(self, keys: tuple[str, ...]) -> frozenset[str]:
        return frozenset(keys)


def _has_photo(files: list[dict]) -> bool:
    return any(item["kind"] == "image" for item in files)


def _with_files(row: dict, files: list[dict], show_photos: bool) -> dict:
    entry: dict = {"role": "assistant" if row.get("role") == "assistant" else "user", "content": str(row.get("body") or "")}
    if not files:
        return entry
    note, images = model_input([dict(item, data=item["data"] if show_photos else b"") for item in files])
    if note:
        entry["files_text"] = note
    if images:
        entry["images"] = images
    return entry
