"""Fixed company roles an owner can assign. Dispatcher and platform admin stay as they are."""

ASSIGNABLE = frozenset({"owner", "admin", "technician"})

LABELS = {
    "owner": "Owner",
    "admin": "Admin",
    "technician": "Technician",
    "dispatcher": "Dispatcher",
    "platform_admin": "Platform admin",
}


class RoleChoice:
    def refusal(self, role: str) -> str | None:
        if role in ASSIGNABLE:
            return None
        return "Choose Owner, Admin, or Technician."

    def label(self, role: str) -> str:
        return LABELS.get(role, "Team member")
