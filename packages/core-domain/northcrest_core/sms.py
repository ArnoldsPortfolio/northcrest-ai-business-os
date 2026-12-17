"""The one failure a text provider raises. The message is safe to show: it never holds a key."""


class SmsSendError(Exception):
    """The provider refused the message or could not be reached."""
