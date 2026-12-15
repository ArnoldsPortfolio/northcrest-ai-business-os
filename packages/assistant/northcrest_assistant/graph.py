"""LangGraph for one Personal Assistant Agent turn. Each node does one thing."""

from langgraph.graph import END, START, StateGraph
from northcrest_governance.service import GovernanceService

from northcrest_assistant.context import ContextBuilder
from northcrest_assistant.nodes.call_model import CallModel
from northcrest_assistant.nodes.load_context import LoadContext
from northcrest_assistant.nodes.propose_next import ProposeNext
from northcrest_assistant.nodes.run_tool import RunTool
from northcrest_assistant.nodes.save_turn import SaveTurn
from northcrest_assistant.ports import FleetReadPort, ModelPort, SuggestionStorePort, ThreadStorePort
from northcrest_assistant.schemas import TurnState
from northcrest_assistant.suggestions.chat_steps import ChatNextSteps
from northcrest_assistant.tools import ToolRunner


class AssistantGraph:
    def __init__(
        self,
        *,
        model: ModelPort,
        fleet: FleetReadPort,
        threads: ThreadStorePort,
        suggestions: SuggestionStorePort,
        tools: ToolRunner,
        governance: GovernanceService | None = None,
        personalities=None,
    ) -> None:
        chosen = governance or GovernanceService.builtin()
        self._load = LoadContext(threads, fleet, ContextBuilder(), chosen, personalities=personalities)
        self._model = CallModel(model, tools, chosen)
        self._tool = RunTool(tools, chosen)
        self._save = SaveTurn(threads, chosen)
        self._next = ProposeNext(ChatNextSteps(), suggestions)
        self._compiled = self._compile()

    def invoke(self, state: dict) -> dict:
        # LangGraph's stubs want TurnState. The nodes take a plain dict and return a partial update.
        return self._compiled.invoke(state, {"recursion_limit": 40})  # type: ignore[arg-type]

    def _compile(self):
        graph = StateGraph(TurnState)
        graph.add_node("load_context", self._load.run)
        graph.add_node("call_model", self._model.run)
        graph.add_node("run_tool", self._tool.run)
        graph.add_node("save_turn", self._save.run)
        graph.add_node("propose_next", self._next.run)
        graph.add_edge(START, "load_context")
        graph.add_conditional_edges("load_context", _after_load, {"call_model": "call_model", "save_turn": "save_turn"})
        graph.add_conditional_edges("call_model", _after_model, {"run_tool": "run_tool", "save_turn": "save_turn"})
        graph.add_conditional_edges("run_tool", _after_tool, {"run_tool": "run_tool", "call_model": "call_model"})
        graph.add_edge("save_turn", "propose_next")
        graph.add_edge("propose_next", END)
        return graph.compile()


def _after_load(state: dict) -> str:
    if state.get("stop_reason"):
        return "save_turn"
    return "call_model"


def _after_model(state: dict) -> str:
    if state.get("pending"):
        return "run_tool"
    return "save_turn"


def _after_tool(state: dict) -> str:
    if state.get("pending"):
        return "run_tool"
    return "call_model"
