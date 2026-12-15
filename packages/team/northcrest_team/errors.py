"""Failures the team desk can explain in plain language."""


class TeamError(Exception):
    """Base for team access failures."""


class TeamForbidden(TeamError):
    """The signed-in role may not do this."""


class TeamRejected(TeamError):
    """The request is not a valid invitation or job update."""


class TeamNotFound(TeamError):
    """The person, invitation, or job is not in this company."""


class TeamConflict(TeamError):
    """The change would leave the company without an owner, or duplicate an invitation."""
