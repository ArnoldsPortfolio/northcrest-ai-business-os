"""Who may read and change tenant workflows.

The tenant id is the session tenant. A platform admin manages workflows only
for that tenant, the same boundary as an owner. Module entitlements stay on
the platform route, which is the one call allowed to name another tenant.
"""

from northcrest_team.permissions import Action, StaffPolicy

_POLICY = StaffPolicy()


def read_refusal(role: str) -> str | None:
    if _POLICY.allows(role, Action.READ_WORKFLOWS):
        return None
    return "Workflows are not available for this role"


def manage_refusal(role: str) -> str | None:
    if _POLICY.allows(role, Action.EDIT_WORKFLOWS):
        return None
    return "Only an owner or a dispatcher can change workflows"
