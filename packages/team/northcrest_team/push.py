"""Send a push to staff phones. A failed push never breaks the work that triggered it."""

import logging
import re

from northcrest_core.push import PushError

OFFICE = ["owner", "dispatcher"]
_TOKEN = re.compile(r"^[0-9a-fA-F]{32,200}$")
log = logging.getLogger(__name__)


class PushRejected(Exception):
    """The request was not valid. The text is safe to show."""


class PushService:
    def __init__(self, store, provider) -> None:
        self._store = store
        self._provider = provider

    @property
    def live(self) -> bool:
        return self._provider.name != "mock"

    def register(self, user_id: str, platform: str, token: str) -> None:
        if platform != "ios":
            raise PushRejected("Only iPhone is supported for now.")
        if not _TOKEN.match(token or ""):
            raise PushRejected("That device token is not valid.")
        self._store.register(user_id, platform, token)

    def remove(self, user_id: str, token: str) -> None:
        self._store.remove(user_id, token)

    def status(self, user_id: str) -> dict:
        note = "Push notifications are on." if self.live else "No push provider is connected yet, so notifications are only recorded."
        return {"provider": self._provider.name, "live": self.live, "devices": self._store.count_for(user_id), "note": note}

    def test(self, user_id: str) -> dict:
        sent = self._send(self._store.tokens_for_user(user_id), "North Crest", "Notifications are working on this phone.", "/settings")
        return {"sent": sent, **self.status(user_id)}

    def notify_office(self, title: str, body: str, href: str) -> int:
        """Owners and dispatchers. Keep titles and bodies free of private details: they show on a locked screen."""
        return self._send(self._store.tokens_for_roles(OFFICE), title, body, href)

    def _send(self, tokens: list[str], title: str, body: str, href: str) -> int:
        sent = 0
        for token in tokens:
            try:
                outcome = self._provider.send(token, title, body, {"href": href})
            except PushError as exc:
                log.warning("push failed: %s", exc)
                continue
            if outcome == "dead":
                self._store.drop(token)
            else:
                sent += 1
        return sent
