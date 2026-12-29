"""Composition root for the Personal Assistant Agent. This is the only place that builds the model and speech clients."""

import logging
import os
from dataclasses import dataclass

from northcrest_adapters.action_log import PostgresActionLog
from northcrest_adapters.action_store import PostgresActionStore
from northcrest_adapters.approval_rules import PostgresApprovalRules
from northcrest_adapters.assistant_store import AssistantSuggestionRepository, AssistantThreadStore
from northcrest_adapters.calendar_writer import PostgresCalendarWriter
from northcrest_adapters.department_access import PostgresDepartmentAccess
from northcrest_adapters.desk_writer import PostgresDeskWriter
from northcrest_adapters.elevenlabs_voice import ElevenLabsSynthesizer
from northcrest_adapters.fleet_read import PostgresFleetRead
from northcrest_adapters.governance_store import PostgresGovernanceStore
from northcrest_adapters.lead_writer import PostgresLeadWriter
from northcrest_adapters.listen_preference import PostgresListenPreference
from northcrest_adapters.mail_desk import PostgresMailDesk
from northcrest_adapters.mock_model import MockModelAdapter
from northcrest_adapters.openai_model import OpenAIModelAdapter
from northcrest_adapters.openai_stream import OpenAITokenStream
from northcrest_adapters.personality_store import PostgresPersonality
from northcrest_assistant.clock import SystemClock
from northcrest_assistant.graph import AssistantGraph
from northcrest_assistant.judge import AssistantJudge
from northcrest_assistant.listen_preference import ListenPreferenceService
from northcrest_assistant.personality import PersonalityService
from northcrest_assistant.ports import ModelPort, VoiceSynthesizer
from northcrest_assistant.service import AssistantService
from northcrest_assistant.speech import ReplySpeech, UnavailableSynthesizer
from northcrest_assistant.tools import ToolRunner
from northcrest_assistant.voice_budget import VoiceAllowance, VoiceBudget
from northcrest_assistant.voices import (
    DEFAULT_MAX_CHARACTERS,
    DEFAULT_MODEL_ID,
    DEFAULT_RATE_LIMIT,
    DEFAULT_WINDOW_SECONDS,
    HAILEY_VOICE_ID,
    VoiceCatalog,
    voice_name,
)
from northcrest_db.automation_writer import PostgresAutomationWriter
from northcrest_db.chat_attachment_store import ChatAttachmentStore
from northcrest_db.home_store import PostgresHome
from northcrest_db.pilot_usage import PilotUsage, capped_mailer
from northcrest_db.usage_store import PostgresModelUsage
from northcrest_governance.documents import FileDocumentCatalog
from northcrest_governance.service import GovernanceService
from northcrest_governance.verifier import ModelJudgeVerifier
from psycopg import Connection

logger = logging.getLogger("northcrest.assistant")
_warned: set[str] = set()
PLACEHOLDER_MODEL = "gpt-6-luna"
LIVE_MODEL = "gpt-4.1-mini"


def configured_model() -> str:
    return os.environ.get("ASSISTANT_MODEL", PLACEHOLDER_MODEL).strip() or PLACEHOLDER_MODEL


def live_model_name(configured: str) -> str:
    """The repo placeholder is not an OpenAI model. A named model is used as set."""
    if configured == PLACEHOLDER_MODEL:
        return LIVE_MODEL
    return configured


@dataclass(frozen=True)
class ModelBinding:
    port: ModelPort
    mode: str
    model_name: str


def build_model_binding() -> ModelBinding:
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    configured = configured_model()
    if not key:
        return ModelBinding(port=MockModelAdapter(), mode="mock", model_name=configured)
    model = live_model_name(configured)
    if model != configured:
        logger.warning("ASSISTANT_MODEL %s is a placeholder; the live call uses %s", configured, model)
    effort = os.environ.get("ASSISTANT_REASONING_EFFORT", "low").strip() or "low"
    port = OpenAIModelAdapter(model=model, api_key=key, reasoning_effort=effort)
    return ModelBinding(port=port, mode="live", model_name=model)


_voice_budget: VoiceBudget | None = None


def allowance_from_env() -> VoiceAllowance:
    return VoiceAllowance(
        max_characters=_int_env("ELEVENLABS_MAX_CHARACTERS", DEFAULT_MAX_CHARACTERS),
        max_requests=_int_env("ELEVENLABS_RATE_LIMIT", DEFAULT_RATE_LIMIT),
        window_seconds=DEFAULT_WINDOW_SECONDS,
    )


def shared_voice_budget() -> VoiceBudget:
    global _voice_budget
    if _voice_budget is None:
        _voice_budget = VoiceBudget(allowance_from_env(), SystemClock())
    return _voice_budget


def reset_voice_budget(allowance: VoiceAllowance | None = None) -> VoiceBudget:
    """Tests replace the process-local window. The desk process keeps one budget."""
    global _voice_budget
    _voice_budget = VoiceBudget(allowance or allowance_from_env(), SystemClock())
    return _voice_budget


def build_voice_binding() -> ReplySpeech:
    key = _text_env("ELEVENLABS_API_KEY", "")
    model_id = _text_env("ELEVENLABS_MODEL_ID", DEFAULT_MODEL_ID)
    voice_id = _text_env("ELEVENLABS_VOICE_ID", HAILEY_VOICE_ID)
    catalog = VoiceCatalog.one(voice_id, voice_name(voice_id))
    synthesizer: VoiceSynthesizer = UnavailableSynthesizer()
    available = False
    if key:
        synthesizer = ElevenLabsSynthesizer(api_key=key, model_id=model_id)
        available = True
    return ReplySpeech(
        synthesizer=synthesizer,
        catalog=catalog,
        budget=shared_voice_budget(),
        available=available,
        model_id=model_id,
    )


def _text_env(name: str, default: str) -> str:
    raw = os.environ.get(name)
    if raw is None:
        return default
    cleaned = raw.strip()
    return cleaned or default


def _int_env(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    if value < 1:
        return default
    return value


def build_listen_preference(conn: Connection) -> ListenPreferenceService:
    return ListenPreferenceService(PostgresListenPreference(conn))


def build_personality(conn: Connection) -> PersonalityService:
    return PersonalityService(PostgresPersonality(conn))


def build_governance(conn: Connection, model: ModelPort | None = None, *, use_judge: bool = False) -> GovernanceService:
    from northcrest_db.consent_records import ConsentRepository

    judge = None
    if use_judge and model is not None:
        judge = ModelJudgeVerifier(AssistantJudge(model))
    return GovernanceService(PostgresGovernanceStore(conn), FileDocumentCatalog(), judge, ConsentRepository(conn))


def build_assistant(conn: Connection, binding: ModelBinding | None = None) -> AssistantService:
    chosen = binding or build_model_binding()
    fleet = PostgresFleetRead(conn)
    threads = AssistantThreadStore(conn)
    suggestions = AssistantSuggestionRepository(conn)
    tools = ToolRunner(fleet, SystemClock())
    governance = build_governance(conn, chosen.port, use_judge=chosen.mode == "live")
    personalities = build_personality(conn)
    graph = AssistantGraph(
        model=chosen.port,
        fleet=fleet,
        threads=threads,
        suggestions=suggestions,
        tools=tools,
        governance=governance,
        personalities=personalities,
    )
    tokens = build_token_stream()
    attach = getattr(tokens, "attach_usage", None)
    if attach is not None:
        attach(PostgresModelUsage(conn).record)
    voice_mode = os.environ.get("ASSISTANT_VOICE_MODE", "push_to_talk").strip() or "push_to_talk"
    return AssistantService(
        graph=graph,
        threads=threads,
        suggestions=suggestions,
        mode=chosen.mode,
        model_name=chosen.model_name,
        voice_mode=voice_mode,
        legacy_graph=os.environ.get("ASSISTANT_LEGACY_GRAPH", "").strip() == "1",
        fleet=fleet,
        tokens=tokens,
        speech_key=_optional_secret("ELEVENLABS_API_KEY"),
        departments=PostgresDepartmentAccess(conn),
        personalities=personalities,
        action_store=PostgresActionStore(conn),
        action_runner=_action_runner(conn),
        lead_writer=PostgresLeadWriter(conn),
        calendar_writer=PostgresCalendarWriter(conn),
        desk_writer=PostgresDeskWriter(conn),
        action_log=PostgresActionLog(conn),
        mail=PostgresMailDesk(conn),
        home=PostgresHome(conn),
        automation=PostgresAutomationWriter(conn),
        pilot=PilotUsage(conn),
        attachments=ChatAttachmentStore(conn),
        approval_rules=PostgresApprovalRules(conn),
    )


def build_token_stream() -> OpenAITokenStream | None:
    key = _optional_secret("OPENAI_API_KEY")
    if not key:
        return None
    return OpenAITokenStream(key, live_model_name(configured_model()))


def _optional_secret(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if value:
        return value
    if name not in _warned:
        _warned.add(name)
        logger.warning("%s is not set", name)
    return ""


def _action_runner(conn):
    """Runs a chat action the moment the owner asks for it."""
    from northcrest_adapters.email_smtp import SmtpMailer
    from northcrest_assistant.action_service import ActionService
    from northcrest_assistant.outbound import OwnerSend
    from northcrest_db.consent_records import ConsentRepository
    from northcrest_db.repositories import MessageRepository

    mailer = capped_mailer(SmtpMailer.from_env(), conn)
    return ActionService(
        PostgresActionStore(conn), OwnerSend(ConsentRepository(conn), MessageRepository(conn)), mailer, PostgresActionLog(conn), PostgresDeskWriter(conn)
    )
