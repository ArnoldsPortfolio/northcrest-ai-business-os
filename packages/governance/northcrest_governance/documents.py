"""Load the governing markdown. The files are the source. This module does not rewrite them."""

from pathlib import Path

from northcrest_governance.models import PolicyDocument

_SHARED = (
    ("constitution", "CONSTITUTION.md", 10),
    ("guardrails", "GUARDRAILS.md", 20),
    ("conditional_behavior", "CONDITIONAL_BEHAVIOR.md", 30),
)

CHARTER_FILES = {
    "supervisor": "charters/supervisor.md",
    "voice": "charters/voice-receptionist.md",
    "intake": "charters/intake.md",
    "qualification": "charters/qualification.md",
    "scheduling": "charters/scheduling.md",
    "quoting": "charters/quoting.md",
    "follow_up": "charters/follow-up.md",
    "crm_sync": "charters/crm-sync.md",
    "payments": "charters/payments.md",
    "reviews": "charters/reviews.md",
    "escalation": "charters/escalation.md",
    "manager_summary": "charters/manager-summary.md",
    "campaign": "charters/campaign.md",
    "hr": "charters/hr.md",
    "personal_assistant": "charters/personal-assistant.md",
}

AGENT_KEYS = tuple(CHARTER_FILES)

_OWNER_PRIORITY = {"sop": 40, "policy": 40, "lesson": 50}


def priority_for(kind: str) -> int:
    return _OWNER_PRIORITY.get(kind, 40)


def find_docs_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / "docs" / "agents" / "CONSTITUTION.md"
        if candidate.is_file():
            return parent / "docs" / "agents"
    raise FileNotFoundError("docs/agents/CONSTITUTION.md")


class FileDocumentCatalog:
    """Reads docs/agents once per process. Missing files fail closed."""

    _cache: tuple[PolicyDocument, ...] | None = None

    def __init__(self, root: Path | None = None) -> None:
        self._root = root or find_docs_root()

    def builtin_documents(self) -> tuple[PolicyDocument, ...]:
        if self._root != find_docs_root():
            return tuple(self._read_all())
        if FileDocumentCatalog._cache is None:
            FileDocumentCatalog._cache = tuple(self._read_all())
        return FileDocumentCatalog._cache

    def _read_all(self) -> list[PolicyDocument]:
        found = [self._shared(kind, name, priority) for kind, name, priority in _SHARED]
        found.extend(self._charter(agent_key, name) for agent_key, name in CHARTER_FILES.items())
        return found

    def _shared(self, kind: str, name: str, priority: int) -> PolicyDocument:
        return PolicyDocument(kind, name, self._read(name), priority, "")

    def _charter(self, agent_key: str, name: str) -> PolicyDocument:
        return PolicyDocument("charter", name, self._read(name), 90, agent_key)

    def _read(self, name: str) -> str:
        path = self._root / name
        if not path.is_file():
            raise FileNotFoundError(path)
        return path.read_text(encoding="utf-8")
