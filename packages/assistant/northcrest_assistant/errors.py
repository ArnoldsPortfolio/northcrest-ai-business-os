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
