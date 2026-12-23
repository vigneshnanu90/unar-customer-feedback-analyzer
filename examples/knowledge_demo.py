"""Synthetic, in-memory contract fixture. No credentials, billing or model calls."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Passage:
    workspace: str
    source: str
    keyword: str
    text: str


@dataclass(frozen=True)
class Answer:
    text: str
    sources: tuple[str, ...] = ()


def fixture_model(question, context):
    """A deterministic substitute for a model, using only supplied passages."""
    if not context:
        return Answer("Insufficient evidence")
    first = context[0]
    return Answer(first.text, (first.source,))


class KnowledgeDemo:
    def __init__(self, model=fixture_model):
        self.model = model
        self.members = {("alice", "north"), ("bob", "south")}
        self.passages = [
            Passage("north", "N1", "retention", "North keeps reports for 30 days."),
            Passage("south", "S1", "retention", "South keeps reports for 90 days."),
        ]
        self.credits = {"north": 2, "south": 2}
        self.completed = {}

    def ask(self, actor, workspace, run_id, question):
        # The fixture assumes a verified actor. Real handlers derive it from identity.
        if (actor, workspace) not in self.members:
            raise PermissionError("Membership required")
        tokens = question.casefold().split()
        context = tuple(p for p in self.passages
                        if p.workspace == workspace and p.keyword in tokens)
        key = (workspace, actor, run_id)
        if key in self.completed:
            original, old_context, answer = self.completed[key]
            if original != question or old_context != context:
                raise ValueError("Changed input or sources require a fresh run")
            return answer
        if self.credits[workspace] < 1:
            raise ValueError("Quota reached")
        self.credits[workspace] -= 1
        try:
            answer = self.model(question, context)
            allowed = {p.source for p in context}
            if not answer.sources:
                answer = Answer("Insufficient evidence")
            elif not set(answer.sources).issubset(allowed):
                raise ValueError("Invalid citations")
            self.completed[key] = (question, context, answer)
            return answer
        except Exception:
            self.credits[workspace] += 1
            raise


if __name__ == "__main__":
    demo = KnowledgeDemo()
    print(demo.ask("alice", "north", "run-1", "What is our retention policy?"))
    print(demo.ask("alice", "north", "run-2", "Who approves requests?"))
