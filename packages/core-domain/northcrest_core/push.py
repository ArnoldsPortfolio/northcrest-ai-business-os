"""Push notification errors shared by the service and its senders."""


class PushError(Exception):
    """A push could not be sent. The text never includes a key or token."""
