"""Scripted model. Used whenever OPENAI_API_KEY is empty. It does not open a network connection."""

from northcrest_assistant.mock_replies import MockReplyWriter
from northcrest_assistant.schemas import ModelReply, ModelRequest, StructuredRequest


class MockModelAdapter:
    def __init__(self) -> None:
        self._writer = MockReplyWriter()

    def respond(self, request: ModelRequest) -> ModelReply:
        text = self._writer.write(self._latest(request), request.fleet)
        return ModelReply(text=text, tool_calls=(), model="mock", input_tokens=0, output_tokens=0, failed=False)

    def structured(self, request: StructuredRequest) -> dict:
        _ = request
        return {"items": []}

    def _latest(self, request: ModelRequest) -> str:
        if not request.messages:
            return ""
        return request.messages[-1].content
