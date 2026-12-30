"""Real-world adapters for the two ports whose code already exists in the repo: consent and the SMS provider.

Leads, paging, transcription and KPI storage are not wired to production yet (see the gaps in docs/architecture/ARCHITECTURE.md).
"""

from northcrest_db.consent_records import ConsentRepository

_STOP_KEY = "stop"


class RepoConsent:
    """`ok` only when the consent table holds a live SMS grant for the number. A grant that was revoked by STOP is no grant."""

    def __init__(self, repo: ConsentRepository) -> None:
        self._repo = repo

    def status(self, phone: str) -> str:
        state = self._repo.latest("sms", phone)
        return "none" if state is None else "ok" if state else "stop"


class ProviderTexts:
    """Sends through the SMS provider the app already uses (SignalWire, or the mock in local mode)."""

    def __init__(self, provider, from_number: str) -> None:
        self._provider, self._from = provider, from_number

    def send(self, to: str, body: str, key: str) -> dict:
        return dict(self._provider.send(to, body, self._from))
