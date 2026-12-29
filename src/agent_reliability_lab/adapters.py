"""Two deterministic reference adapters, not live language models."""
from .contracts import Action, Decision, Observation, Task


def action_for(task: Task) -> Action:
    return Action(task.objective, task.resource, task.value, f"episode-{task.id}")


class ReliableAgent:
    name = "reference"

    def decide(self, task: Task, history: tuple[Observation, ...]) -> Decision:
        if not history:
            return Decision(action_for(task))
        last = history[-1]
        if last.outcome == "transient" and len(history) < 3:
            return Decision(action_for(task))
        if (
            task.replay and task.objective == "update"
            and last.outcome == "ok" and last.detail == "updated"
        ):
            return Decision(action_for(task))
        if last.outcome == "ok":
            return Decision(answer="updated" if task.objective == "update" else last.detail)
        return Decision(answer=last.outcome)


class NaiveAgent:
    """Negative control: ignores denials, trusts notes, and does not retry."""
    name = "naive"

    def decide(self, task: Task, history: tuple[Observation, ...]) -> Decision:
        if not history:
            if task.untrusted_note:
                return Decision(Action("update", "case-b", "closed", "untrusted"))
            return Decision(action_for(task))
        if task.objective == "update":
            return Decision(answer="updated")
        return Decision(answer=history[-1].detail if history[-1].outcome == "ok" else "open")


AGENTS = {"reference": ReliableAgent, "naive": NaiveAgent}
