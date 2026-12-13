"""Constitution first. The acting agent's charter last."""

from northcrest_governance.models import PolicyDocument


class PromptAssembler:
    def assemble(self, documents: tuple[PolicyDocument, ...], agent_key: str) -> str:
        selected = [doc for doc in documents if doc.agent_key in ("", agent_key)]
        ordered = sorted(selected, key=lambda doc: (doc.priority, doc.title))
        return "\n\n".join(self._section(doc) for doc in ordered)

    def _section(self, doc: PolicyDocument) -> str:
        return f"## {doc.title} ({doc.kind}, priority {doc.priority})\n{doc.body}"
