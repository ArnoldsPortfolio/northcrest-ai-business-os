"""Failures the chat route can map to HTTP. None of these carry secrets."""


class AssistantForbidden(Exception):
    def __init__(self, detail: str) -> None:
        super().__init__(detail)


class AssistantNotFound(Exception):
    def __init__(self) -> None:
        super().__init__("Thread not found")


class AssistantRejected(Exception):
    def __init__(self, detail: str) -> None:
        super().__init__(detail)


class VoiceRejected(Exception):
    def __init__(self, detail: str) -> None:
        super().__init__(detail)


class VoiceLimited(Exception):
    def __init__(self, detail: str = "Voice is busy. Try again in a minute") -> None:
        super().__init__(detail)


class VoiceUnavailable(Exception):
    def __init__(self) -> None:
        super().__init__("Voice unavailable")


class VoiceUpstreamError(Exception):
    """The speech vendor failed. The message stays generic so a key or body is not echoed."""

    def __init__(self, reason: str = "") -> None:
        # The reason names the status only, so no key or vendor body is echoed.
        self.reason = reason
        super().__init__("Voice synthesis failed")
