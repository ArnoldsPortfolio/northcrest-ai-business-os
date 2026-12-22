"""Chat history is per agent. A rename or delete stays with the owner who started it."""

from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from northcrest_assistant.errors import AssistantNotFound, AssistantRejected
from northcrest_assistant.service import AssistantService

from assistant_fakes import MemorySuggestions, MemoryThreads


class _Departments:
    def enabled(self) -> frozenset[str]:
        return frozenset({"sales"})

    def replace(self, keys: tuple[str, ...]) -> frozenset[str]:
        return frozenset(keys)


def _service() -> tuple[AssistantService, MemoryThreads]:
    threads = MemoryThreads()
    service = AssistantService(
        graph=None,  # type: ignore[arg-type]
        threads=threads,
        suggestions=MemorySuggestions(),
        mode="mock",
        model_name="gpt-6-luna",
        voice_mode="push_to_talk",
        departments=_Departments(),
    )
    return service, threads


def test_history_is_listed_per_agent_and_can_be_renamed_or_deleted() -> None:
    service, _threads = _service()
    personal = service.open_thread("owner", "user-1", "text", "personal-assistant")
    quotes = service.open_thread("owner", "user-1", "text", "sales-quotes")
    service.rename_thread("owner", "user-1", quotes["id"], "  Open quotes  ")
    listed = service.list_threads("owner", "user-1", "sales-quotes")
    assert [item["id"] for item in listed["items"]] == [quotes["id"]]
    assert listed["items"][0]["title"] == "Open quotes"
    personal_list = service.list_threads("owner", "user-1", "personal-assistant")
    assert [item["id"] for item in personal_list["items"]] == [personal["id"]]
    assert service.delete_thread("owner", "user-1", quotes["id"]) == {"deleted": True}
    assert service.list_threads("owner", "user-1", "sales-quotes")["items"] == []
    assert service.list_threads("owner", "user-1", "personal-assistant")["items"]


def test_another_user_cannot_rename_or_delete_the_chat() -> None:
    service, _threads = _service()
    opened = service.open_thread("owner", "user-1", "text")
    with pytest.raises(AssistantNotFound):
        service.rename_thread("owner", "user-2", opened["id"], "Stolen")
    with pytest.raises(AssistantNotFound):
        service.delete_thread("dispatcher", "user-2", opened["id"])
    assert service.thread("owner", "user-1", opened["id"])["thread"]["id"] == opened["id"]


def test_blank_and_long_titles_are_rejected() -> None:
    service, _threads = _service()
    opened = service.open_thread("owner", "user-1", "text")
    for title in ("", "   ", "x" * 81):
        with pytest.raises(AssistantRejected):
            service.rename_thread("owner", "user-1", opened["id"], title)
    assert service.thread("owner", "user-1", opened["id"])["thread"]["title"] == ""


def test_chat_history_revision_is_the_single_head() -> None:
    root = Path(__file__).resolve().parents[1]
    script = ScriptDirectory.from_config(Config(str(root / "alembic.ini")))
    assert script.get_heads() == ["0071_receptionist_call_transfers"]
