"""Per-role tool permissions. Unknown tools are refused."""

_READ = frozenset({"fleet_counts", "fleet_metrics", "fleet_activity", "list_records", "recent_events"})
_PROPOSE = frozenset({"propose_banned_term", "propose_lesson", "flag_violation"})
_CHAT_ROLES = frozenset({"owner", "dispatcher"})


class ToolPermissions:
    def is_tool(self, name: str) -> bool:
        return name in _READ or name in _PROPOSE

    def allows(self, role: str, tool_name: str) -> bool:
        if not self.is_tool(tool_name):
            return False
        return role in _CHAT_ROLES
