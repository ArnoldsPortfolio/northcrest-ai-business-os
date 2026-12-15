"""Failures the spend routes map to HTTP."""


class SpendError(Exception):
    """Base for spend failures the route maps to HTTP."""


class SpendForbidden(SpendError):
    """The session role may not record spend."""


class SpendRejected(SpendError):
    """The amount or the date is not usable."""
