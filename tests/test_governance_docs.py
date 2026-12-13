"""Governing markdown loads from the installed package, not only a checkout."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from northcrest_governance.documents import DocsRootFinder, FileDocumentCatalog, PackagedDocs, RepoDocs, find_docs_root

_REPO = Path(__file__).resolve().parents[1]
_AGENTS = _REPO / "docs" / "agents"
_CONSTITUTION = (_AGENTS / "CONSTITUTION.md").read_text(encoding="utf-8")
_SKIP = {"node_modules", "__pycache__", ".pytest_cache", ".git", ".venv", "dist", ".next"}


class _Hit:
    def __init__(self, root: Path) -> None:
        self._root = root

    def locate(self) -> Path | None:
        return self._root


class _Miss:
    def locate(self) -> Path | None:
        return None


class _Explode:
    def locate(self) -> Path | None:
        raise AssertionError("a later location was consulted")


def test_checkout_does_not_vendor_a_second_copy() -> None:
    assert PackagedDocs().locate() is None


def test_repo_checkout_loads_the_constitution() -> None:
    assert find_docs_root() == _AGENTS.resolve()
    assert _constitution(FileDocumentCatalog()) == _CONSTITUTION


def test_blank_env_root_falls_through_to_the_repo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NORTHCREST_DOCS_ROOT", "   ")
    assert find_docs_root() == _AGENTS


def test_env_root_is_used_when_the_package_copy_is_absent(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    (tmp_path / "CONSTITUTION.md").write_text("# Agent constitution\n\nfrom-the-env-root\n", encoding="utf-8")
    monkeypatch.setenv("NORTHCREST_DOCS_ROOT", str(tmp_path))
    assert find_docs_root() == tmp_path.resolve()


def test_env_root_without_a_constitution_fails_clearly(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("NORTHCREST_DOCS_ROOT", str(tmp_path))
    with pytest.raises(FileNotFoundError, match="NORTHCREST_DOCS_ROOT"):
        find_docs_root()


def test_repo_walk_misses_a_tree_without_docs(tmp_path: Path) -> None:
    assert RepoDocs(tmp_path / "pkg" / "documents.py").locate() is None


def test_missing_docs_name_every_place() -> None:
    finder = DocsRootFinder((_Miss(), _Miss(), _Miss()))
    with pytest.raises(FileNotFoundError) as caught:
        finder.find()
    message = str(caught.value)
    assert "bundled_agents" in message
    assert "NORTHCREST_DOCS_ROOT" in message
    assert "docs/agents" in message


def test_package_location_is_first(tmp_path: Path) -> None:
    packaged = tmp_path / "packaged"
    finder = DocsRootFinder((_Hit(packaged), _Explode(), _Explode()))
    assert finder.find() == packaged


def test_env_location_is_second(tmp_path: Path) -> None:
    override = tmp_path / "override"
    finder = DocsRootFinder((_Miss(), _Hit(override), _Explode()))
    assert finder.find() == override


def test_api_image_copies_the_governing_documents() -> None:
    text = (_REPO / "infra/docker/Dockerfile.api").read_text(encoding="utf-8")
    assert "COPY docs/agents docs/agents" in text
    voice = (_REPO / "infra/docker/Dockerfile.voice").read_text(encoding="utf-8")
    assert "northcrest_governance" not in voice
    assert "docs/agents" not in voice


def test_installed_package_loads_the_constitution_outside_the_repo(tmp_path: Path) -> None:
    context = _image_context(tmp_path / "context")
    python = _venv(tmp_path / "venv")
    _pip(python, context)
    script = tmp_path / "load_constitution.py"
    script.write_text(_LOAD_SCRIPT, encoding="utf-8")
    env = _clean_env()
    env["NORTHCREST_DOCS_ROOT"] = "/tmp/northcrest-docs-missing"
    completed = subprocess.run(
        [str(python), str(script), _CONSTITUTION],
        cwd="/tmp",
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr


def _constitution(catalog: FileDocumentCatalog) -> str:
    match = next(item for item in catalog.builtin_documents() if item.kind == "constitution")
    return match.body


def _venv(path: Path) -> Path:
    _checked([sys.executable, "-m", "venv", str(path)])
    return path / "bin" / "python"


def _pip(python: Path, project: Path) -> None:
    _checked([str(python), "-m", "pip", "install", "setuptools", "wheel"])
    _checked([str(python), "-m", "pip", "install", "--no-deps", "--no-build-isolation", str(project)])


def _image_context(dest: Path) -> Path:
    dest.mkdir(parents=True)
    for name in ("pyproject.toml", "setup.py", "MANIFEST.in", "alembic.ini"):
        shutil.copy2(_REPO / name, dest / name)
    for folder in ("alembic", "packages", "apps"):
        shutil.copytree(_REPO / folder, dest / folder, ignore=_ignore)
    (dest / "docs").mkdir()
    shutil.copytree(_REPO / "docs" / "agents", dest / "docs" / "agents", ignore=_ignore)
    return dest


def _ignore(_directory: str, names: list[str]) -> set[str]:
    return {name for name in names if name in _SKIP}


def _clean_env() -> dict[str, str]:
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    env.pop("NORTHCREST_DOCS_ROOT", None)
    env["PYTHONNOUSERSITE"] = "1"
    return env


def _checked(cmd: list[str]) -> None:
    completed = subprocess.run(cmd, check=False, capture_output=True, text=True)
    if completed.returncode != 0:
        raise AssertionError(completed.stdout + "\n" + completed.stderr)


_LOAD_SCRIPT = """
import sys
from northcrest_governance.documents import FileDocumentCatalog, find_docs_root

expected = sys.argv[1]
root = find_docs_root()
assert "site-packages" in root.parts, root
loaded = (root / "CONSTITUTION.md").read_text(encoding="utf-8")
assert loaded == expected
assert (root / "GUARDRAILS.md").is_file()
assert (root / "CONDITIONAL_BEHAVIOR.md").is_file()
assert (root / "charters" / "intake.md").is_file()
body = next(item.body for item in FileDocumentCatalog().builtin_documents() if item.kind == "constitution")
assert body == expected
"""
