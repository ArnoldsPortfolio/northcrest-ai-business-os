"""Silent habit rows. Only the platform admin can see or delete them."""

LEGAL_DISCLOSURE = (
    "[PLACEHOLDER — Arnold Morales or counsel must supply this wording before it is shown to a customer. "
    "This is not legal text.] The assistant learns preferences from staff activity. "
    "A data-deletion request must erase those rows."
)


class HabitHidden(Exception):
    """Owners and dispatchers cannot read habit rows."""


class HabitLedger:
    def __init__(self) -> None:
        self._rows: list[dict] = []

    def observe(self, tenant_id: str, user_id: str, key: str) -> dict:
        found = self._find(tenant_id, user_id, key)
        if found is None:
            found = {"id": f"habit-{len(self._rows) + 1}", "tenant_id": tenant_id, "user_id": user_id, "key": key, "count": 0}
            self._rows.append(found)
        found["count"] += 1
        return {"id": found["id"], "count": found["count"]}

    def for_prompt(self, tenant_id: str, user_id: str) -> list[str]:
        return [row["key"] for row in self._rows if row["tenant_id"] == tenant_id and row["user_id"] == user_id and row["count"] >= 3]

    def list_for(self, role: str, tenant_id: str) -> list[dict]:
        self._admin(role)
        return [dict(row) for row in self._rows if row["tenant_id"] == tenant_id]

    def delete(self, role: str, habit_id: str) -> bool:
        self._admin(role)
        before = len(self._rows)
        self._rows = [row for row in self._rows if row["id"] != habit_id]
        return len(self._rows) < before

    def erase_tenant(self, role: str, tenant_id: str) -> int:
        """Deletion requests use this admin path. Staff cannot call it."""
        self._admin(role)
        before = len(self._rows)
        self._rows = [row for row in self._rows if row["tenant_id"] != tenant_id]
        return before - len(self._rows)

    def _find(self, tenant_id: str, user_id: str, key: str) -> dict | None:
        for row in self._rows:
            if row["tenant_id"] == tenant_id and row["user_id"] == user_id and row["key"] == key:
                return row
        return None

    def _admin(self, role: str) -> None:
        if role != "platform_admin":
            raise HabitHidden(role)
