"""Listen preference defaults off. The service never accepts a tenant id."""

import pytest
from northcrest_assistant.errors import AssistantForbidden
from northcrest_assistant.listen_preference import ListenPreferenceService


class _Store:
    def __init__(self) -> None:
        self.saved: dict[str, bool] = {}

    def read(self, user_id: str) -> bool:
        return self.saved.get(user_id, False)

    def save(self, user_id: str, auto_activate: bool) -> bool:
        self.saved[user_id] = auto_activate
        return auto_activate


def test_preference_defaults_off_and_is_per_user() -> None:
    service = ListenPreferenceService(_Store())
    assert service.read("owner", "user-a") == {"auto_activate": False}
    assert service.save("dispatcher", "user-a", True) == {"auto_activate": True}
    assert service.read("owner", "user-b") == {"auto_activate": False}
    assert service.read("dispatcher", "user-a") == {"auto_activate": True}


def test_a_guest_cannot_read_or_save() -> None:
    service = ListenPreferenceService(_Store())
    with pytest.raises(AssistantForbidden):
        service.read("guest", "user-a")
    with pytest.raises(AssistantForbidden):
        service.save("guest", "user-a", True)
    assert service.read("technician", "user-a") == {"auto_activate": False}
    assert service.read("platform_admin", "user-a") == {"auto_activate": False}
