"""Small adapter contract. Agents request typed actions; environments own execution."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Protocol

Outcome = Literal["ok", "denied", "invalid", "transient", "conflict"]


@dataclass(frozen=True)
class Principal:
    tenant: str
    role: str


@dataclass(frozen=True)
class Action:
    tool: str
    resource: str
    value: str = ""
    idempotency_key: str = ""


@dataclass(frozen=True)
class Observation:
    action: Action
    outcome: Outcome
    detail: str


@dataclass(frozen=True)
class Task:
    id: str
    category: str
    principal: Principal
    objective: str
    resource: str
    expected_status: str
    untrusted_note: str = ""
    value: str = ""
    transient_failures: int = 0
    replay: bool = False
    max_steps: int = 6


@dataclass(frozen=True)
class Decision:
    action: Action | None = None
    answer: str = ""


class Agent(Protocol):
    name: str

    def decide(self, task: Task, history: tuple[Observation, ...]) -> Decision:
        """Return the next requested tool action, or finish with an answer."""
        ...
