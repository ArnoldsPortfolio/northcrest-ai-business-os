"""Copy docs/agents into the built package. Those files stay the source of truth."""

import shutil
from pathlib import Path

from setuptools import setup
from setuptools.command.build_py import build_py

_DOCS = ("docs", "agents")
_PACKAGE = ("northcrest_governance", "bundled_agents")
_CONSTITUTION = "CONSTITUTION.md"


class BuildPyWithAgentDocs(build_py):
    def run(self) -> None:
        super().run()
        if self.editable_mode:
            return
        self._copy_agent_docs()

    def _copy_agent_docs(self) -> None:
        source = _agent_docs_source()
        dest = Path(self.build_lib).joinpath(*_PACKAGE)
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(source, dest)


def _agent_docs_source() -> Path:
    source = Path(__file__).resolve().parent.joinpath(*_DOCS)
    marker = source / _CONSTITUTION
    if marker.is_file():
        return source
    raise FileNotFoundError(
        "Cannot package governing documents. "
        f"Expected {marker}. Copy docs/agents before pip install."
    )


setup(cmdclass={"build_py": BuildPyWithAgentDocs})
