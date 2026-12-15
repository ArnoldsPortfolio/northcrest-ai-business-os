"""Per-role tool permissions. Unknown tools are refused."""

from northcrest_team.permissions import Action, StaffPolicy

_READ = frozenset({"fleet_counts", "fleet_metrics", "fleet_activity", "list_records", "recent_events"})
_PROPOSE = frozenset({"propose_banned_term", "propose_lesson", "flag_violation"})


class ToolPermissions:
    def __init__(self, policy: StaffPolicy | None = None) -> None:
        self._policy = policy or StaffPolicy()

    def is_tool(self, name: str) -> bool:
        return name in _READ or name in _PROPOSE

    def allows(self, role: str, tool_name: str) -> bool:
        if not self.is_tool(tool_name):
            return False
        return self._policy.allows(role, Action.USE_ASSISTANT)
