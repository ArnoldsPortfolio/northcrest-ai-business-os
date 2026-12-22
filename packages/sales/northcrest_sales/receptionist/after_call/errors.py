"""Typed failures from the after-call grading model."""


class AfterCallGraderError(Exception):
    """Base error for a grading model that could not finish."""


class GraderTimeoutError(AfterCallGraderError):
    """The grading model did not answer in time."""


class GraderRateLimitError(AfterCallGraderError):
    """The grading model refused the request because of a rate limit."""


class GraderInvalidJsonError(AfterCallGraderError):
    """The grading model returned text that is not a complete grade."""


class GraderMissingApiKeyError(AfterCallGraderError):
    """A live grade was requested with no API key."""
