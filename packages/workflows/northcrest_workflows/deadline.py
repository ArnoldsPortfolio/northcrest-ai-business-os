"""Cooperative step deadline. The graph shares one database connection, so it cannot be killed from another thread."""

import time
from contextvars import ContextVar

_deadline: ContextVar[float | None] = ContextVar("workflow_deadline", default=None)


def bind_deadline(seconds: float):
    return _deadline.set(time.monotonic() + seconds)


def reset_deadline(token) -> None:
    _deadline.reset(token)


def check_deadline() -> None:
    moment = _deadline.get()
    if moment is not None and time.monotonic() >= moment:
        from northcrest_workflows.errors import NodeTimeout

        raise NodeTimeout("The step passed its timeout")
