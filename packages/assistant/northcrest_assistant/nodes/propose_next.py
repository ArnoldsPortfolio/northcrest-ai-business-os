"""Store the chat turn's next steps. A clear desk returns one unsaved fallback."""

from northcrest_assistant.agent_catalog import PERSONAL_KEY
from northcrest_assistant.ports import SuggestionStorePort
from northcrest_assistant.schemas import NewSuggestion, Suggestion
from northcrest_assistant.suggestions.chat_steps import ChatNextSteps
from northcrest_assistant.suggestions.present import SuggestionPresenter


class ProposeNext:
    def __init__(self, steps: ChatNextSteps, suggestions: SuggestionStorePort) -> None:
        self._steps = steps
        self._suggestions = suggestions
        self._presenter = SuggestionPresenter()

    def run(self, state: dict) -> dict:
        agent_key = state.get("agent_key") or PERSONAL_KEY
        proposed = self._steps.propose(state.get("fleet") or {}, state["thread_id"], self._context(state))
        if not proposed:
            if agent_key != PERSONAL_KEY:
                return {"suggestions": []}
            return {"suggestions": [self._steps.fallback()]}
        stored = [self._keep(item) for item in proposed]
        return {"suggestions": self._presenter.many(stored)}

    def _context(self, state: dict) -> str:
        """The chat so far: earlier lines, the owner's line, and the reply just written."""
        lines = [str(item.get("content") or "") for item in state.get("history") or []]
        return "\n".join([*lines[-3:], str(state.get("user_text") or ""), str(state.get("reply_text") or ""), str(state.get("context") or "")])

    def _keep(self, item: NewSuggestion) -> Suggestion:
        inserted = self._suggestions.insert_if_new(item)
        if inserted is not None:
            return inserted
        existing = self._suggestions.find_proposed(item.dedupe_key)
        if existing is not None:
            return existing
        return self._unsaved(item)

    def _unsaved(self, item: NewSuggestion) -> Suggestion:
        return Suggestion(
            id="",
            thread_id=item.thread_id,
            rule_key=item.rule_key,
            title=item.title,
            reason=item.reason,
            action_kind=item.action_kind,
            gate_kind=item.gate_kind,
            required_role=item.required_role,
            priority=item.priority,
            money_impact_amount=item.money_impact_amount,
            score=item.score,
            status="proposed",
            dedupe_key=item.dedupe_key,
        )
