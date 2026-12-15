"""Staff policy. Unknown roles are refused."""

import pytest
from northcrest_team.errors import TeamForbidden
from northcrest_team.permissions import Action, StaffPolicy


def test_owner_has_team_and_money_and_everyone_else_is_narrow() -> None:
    policy = StaffPolicy()
    assert policy.allows("owner", Action.INVITE)
    assert policy.allows("owner", Action.READ_FINANCIALS)
    assert policy.allows("owner", Action.EDIT_WORKFLOWS)
    assert policy.allows("admin", Action.MANAGE_LEADS)
    assert policy.allows("admin", Action.MANAGE_SCHEDULE)
    assert not policy.allows("admin", Action.INVITE)
    assert not policy.allows("admin", Action.CHANGE_ROLE)
    assert not policy.allows("admin", Action.REMOVE_MEMBER)
    assert not policy.allows("admin", Action.READ_FINANCIALS)
    assert not policy.allows("admin", Action.EDIT_WORKFLOWS)
    assert policy.allows("technician", Action.UPDATE_JOB_STATUS)
    assert policy.allows("technician", Action.VIEW_ASSIGNED_JOBS)
    assert not policy.allows("technician", Action.UPDATE_ANY_JOB)
    assert not policy.allows("technician", Action.INVITE)
    assert not policy.allows("technician", Action.READ_FINANCIALS)
    assert not policy.allows("technician", Action.MANAGE_LEADS)
    assert not policy.allows("technician", Action.EDIT_WORKFLOWS)
    assert not policy.allows("dispatcher", Action.INVITE)
    assert policy.allows("dispatcher", Action.READ_FINANCIALS)
    assert not policy.allows("platform_admin", Action.INVITE)
    assert policy.allows("platform_admin", Action.USE_ASSISTANT)
    assert policy.allows("technician", Action.USE_ASSISTANT)
    assert policy.allows("admin", Action.USE_ASSISTANT)
    assert not policy.allows("guest", Action.READ_LEADS)


def test_unknown_role_is_refused() -> None:
    with pytest.raises(TeamForbidden):
        StaffPolicy().require("guest", Action.READ_LEADS)
