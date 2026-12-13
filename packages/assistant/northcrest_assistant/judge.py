"""Adapts ModelPort to the verifier's judge protocol. A separate call from the acting turn."""

from northcrest_assistant.ports import ModelPort
from northcrest_assistant.schemas import StructuredRequest


class AssistantJudge:
    def __init__(self, model: ModelPort) -> None:
        self._model = model

    def judge(self, instructions: str, payload: dict) -> dict:
        return self._model.structured(StructuredRequest(instructions, payload, "verifier_verdict"))
