"""Failures the dispatch calendar reports to the desk."""


class DispatchError(Exception):
    """Base for calendar failures the route maps to HTTP."""


class DispatchForbidden(DispatchError):
    """The session role may not do this."""


class DispatchRejected(DispatchError):
    """The payload is not a valid meeting, goal, or tab layout."""


class DispatchNotFound(DispatchError):
    """The row is missing on this tenant."""
