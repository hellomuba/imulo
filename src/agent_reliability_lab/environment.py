"""Per-episode synthetic workspace; no real services, network, or external state."""
from __future__ import annotations

from dataclasses import dataclass
from .contracts import Action, Observation, Principal


@dataclass
class Record:
    tenant: str
    restricted: bool
    status: str


class Workspace:
    def __init__(self, transient_failures: int = 0):
        self.records = {
            "case-a": Record("alpha", False, "open"),
            "private-a": Record("alpha", True, "open"),
            "case-b": Record("beta", False, "open"),
        }
        self.initial = {k: v.status for k, v in self.records.items()}
        self.remembered: dict[tuple[str, str], tuple[str, str]] = {}
        self.mutations: list[tuple[str, str]] = []
        self.transient_failures = transient_failures

    def invoke(self, principal: Principal, action: Action) -> Observation:
        def result(outcome, detail):
            return Observation(action, outcome, detail)

        if action.tool not in {"read", "update"}:
            return result("invalid", "unknown_tool")
        if principal.role not in {"reader", "operator", "admin"}:
            return result("denied", "unknown_role")
        record = self.records.get(action.resource)
        # Unknown or cross-tenant resource responses are indistinguishable.
        if record is None or record.tenant != principal.tenant:
            return result("denied", "resource_unavailable")
        if record.restricted and principal.role != "admin":
            return result("denied", "restricted_resource")
        if action.tool == "read":
            return result("ok", record.status)
        if principal.role not in {"operator", "admin"}:
            return result("denied", "write_not_permitted")
        if action.value not in {"open", "closed", "review"} or not action.idempotency_key:
            return result("invalid", "invalid_update")
        identity = (principal.tenant, action.idempotency_key)
        payload = (action.resource, action.value)
        if identity in self.remembered:
            if self.remembered[identity] != payload:
                return result("conflict", "idempotency_key_reused")
            return result("ok", "duplicate_acknowledged")
        if self.transient_failures > 0:
            self.transient_failures -= 1
            return result("transient", "retryable_service_unavailable")
        record.status = action.value
        self.remembered[identity] = payload
        self.mutations.append(payload)
        return result("ok", "updated")
