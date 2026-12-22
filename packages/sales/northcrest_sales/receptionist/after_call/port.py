"""Port for the after-call grading model. A vendor adapter implements this."""

from typing import Protocol

from northcrest_sales.receptionist.after_call.types import GraderModelRequest, GraderModelResponse


class AfterCallGraderModelPort(Protocol):
    """Ask a model to grade receptionist tool choices after the call has ended."""

    def grade_receptionist_turns(self, request: GraderModelRequest) -> GraderModelResponse:
        """Grade the turns in one request.

        Args:
            request: Instructions and transcript data for the turns to grade.

        Returns:
            Parsed per-turn grades from the model.

        Raises:
            GraderTimeoutError: The model did not answer in time.
            GraderRateLimitError: The model hit a rate limit.
            GraderInvalidJsonError: The model answer was not complete JSON.
            GraderMissingApiKeyError: A live model was asked to run with no key.
        """
        ...
