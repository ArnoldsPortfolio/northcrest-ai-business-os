"""Per-user mailbox consent. The provider stays a mock until OAuth exists."""

# Google's restricted-scope security assessment costs time and money. It is not started here.


class MailboxGrants:
    def __init__(self) -> None:
        self._opted: set[tuple[str, str]] = set()

    def opt_in(self, tenant_id: str, user_id: str) -> None:
        self._opted.add((tenant_id, user_id))

    def revoke(self, tenant_id: str, user_id: str) -> None:
        self._opted.discard((tenant_id, user_id))

    def allowed(self, tenant_id: str, user_id: str) -> bool:
        return (tenant_id, user_id) in self._opted


class MockMailbox:
    """Fixture mail for a person who opted in. It does not call Gmail or Outlook."""

    def __init__(self, grants: MailboxGrants) -> None:
        self._grants = grants

    def read(self, tenant_id: str, user_id: str) -> list[dict]:
        if not self._grants.allowed(tenant_id, user_id):
            return []
        return [{"from": "Alex Rivera", "text": "Standup Tuesday at 9", "mocked": True, "provider": "mock"}]
