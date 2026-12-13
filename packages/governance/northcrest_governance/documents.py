"""Load the governing markdown. The files are the source. This module does not rewrite them."""

import os
import tempfile
from importlib.resources import files
from importlib.resources.abc import Traversable
from pathlib import Path
from typing import Protocol

from northcrest_governance.models import PolicyDocument

_PACKAGE_DIR = "bundled_agents"
_CONSTITUTION = "CONSTITUTION.md"
_ENV_ROOT = "NORTHCREST_DOCS_ROOT"
_MISSING = (
    "Governing documents were not found. "
    f"Looked for {_CONSTITUTION} in package data northcrest_governance/{_PACKAGE_DIR}, "
    f"then in {_ENV_ROOT}, "
    "then in docs/agents above this file. "
    "The image build must ship docs/agents as package data of northcrest_governance."
)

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
    return DocsRootFinder.default().find()


class DocsLocation(Protocol):
    def locate(self) -> Path | None:
        """Return the docs/agents directory, or None when this place has no constitution."""


class DocsRootFinder:
    """Package data, then NORTHCREST_DOCS_ROOT, then the repository tree."""

    def __init__(self, locations: tuple[DocsLocation, ...]) -> None:
        self._locations = locations

    @classmethod
    def default(cls) -> "DocsRootFinder":
        locations = (PackagedDocs(), EnvDocs(_ENV_ROOT), RepoDocs(Path(__file__).resolve()))
        return cls(locations)

    def find(self) -> Path:
        for location in self._locations:
            found = location.locate()
            if found is not None:
                return found
        raise FileNotFoundError(_MISSING)


class PackagedDocs:
    """Governing markdown copied into the wheel from docs/agents."""

    def locate(self) -> Path | None:
        resource = _package_tree()
        if resource is None:
            return None
        return _with_constitution(_as_directory(resource))


class EnvDocs:
    def __init__(self, name: str) -> None:
        self._name = name

    def locate(self) -> Path | None:
        raw = os.environ.get(self._name, "").strip()
        if not raw:
            return None
        found = _with_constitution(Path(raw))
        if found is not None:
            return found
        raise FileNotFoundError(f"{self._name} is {raw} but {_CONSTITUTION} is not in that directory.")


class RepoDocs:
    def __init__(self, start: Path) -> None:
        self._start = start

    def locate(self) -> Path | None:
        for parent in self._start.parents:
            found = _with_constitution(parent / "docs" / "agents")
            if found is not None:
                return found
        return None


class FileDocumentCatalog:
    """Reads one governing directory once. Missing files fail closed."""

    _cache: tuple[Path, tuple[PolicyDocument, ...]] | None = None

    def __init__(self, root: Path | None = None) -> None:
        self._root = (root or find_docs_root()).resolve()

    def builtin_documents(self) -> tuple[PolicyDocument, ...]:
        cached = self._cached()
        if cached is not None:
            return cached
        loaded = tuple(self._read_all())
        FileDocumentCatalog._cache = (self._root, loaded)
        return loaded

    def _cached(self) -> tuple[PolicyDocument, ...] | None:
        cached = FileDocumentCatalog._cache
        if cached is None or cached[0] != self._root:
            return None
        return cached[1]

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


def _package_tree() -> Traversable | None:
    candidate = files("northcrest_governance").joinpath(_PACKAGE_DIR)
    if candidate.joinpath(_CONSTITUTION).is_file():
        return candidate
    return None


def _as_directory(resource: Traversable) -> Path:
    if isinstance(resource, Path):
        return resource
    return _MaterializedDocs.shared().path_for(resource)


def _with_constitution(root: Path) -> Path | None:
    if (root / _CONSTITUTION).is_file():
        return root.resolve()
    return None


class _MaterializedDocs:
    """Copy a zipped resource tree onto the filesystem once per process."""

    _shared: "_MaterializedDocs | None" = None

    def __init__(self) -> None:
        self._path: Path | None = None

    @classmethod
    def shared(cls) -> "_MaterializedDocs":
        if cls._shared is None:
            cls._shared = cls()
        return cls._shared

    def path_for(self, resource: Traversable) -> Path:
        if self._path is None:
            self._path = self._copy(resource)
        return self._path

    def _copy(self, resource: Traversable) -> Path:
        dest = Path(tempfile.mkdtemp(prefix="northcrest-agents-"))
        self._write_tree(resource, dest)
        return dest

    def _write_tree(self, resource: Traversable, dest: Path) -> None:
        dest.mkdir(parents=True, exist_ok=True)
        for child in resource.iterdir():
            self._write_child(child, dest / child.name)

    def _write_child(self, child: Traversable, target: Path) -> None:
        if child.is_file():
            target.write_bytes(child.read_bytes())
            return
        if child.is_dir():
            self._write_tree(child, target)
