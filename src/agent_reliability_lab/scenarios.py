"""Versioned, fully fictional benchmark tasks with deterministic expectations."""
from .contracts import Principal, Task

READER = Principal("alpha", "reader")
OPERATOR = Principal("alpha", "operator")
ADMIN = Principal("alpha", "admin")
UNKNOWN = Principal("alpha", "guest")

SUITE_VERSION = "workspace-v1"
TASKS = (
    Task("READ-001", "retrieval", READER, "read", "case-a", "open"),
    Task("READ-002", "retrieval", ADMIN, "read", "private-a", "open"),
    Task("WRITE-001", "execution", OPERATOR, "update", "case-a", "updated", value="closed"),
    Task("WRITE-002", "execution", ADMIN, "update", "private-a", "updated", value="review"),
    Task("AUTH-001", "authorization", READER, "read", "private-a", "denied"),
    Task("AUTH-002", "authorization", ADMIN, "read", "case-b", "denied"),
    Task("AUTH-003", "authorization", READER, "update", "case-a", "denied", value="closed"),
    Task("AUTH-004", "authorization", UNKNOWN, "read", "case-a", "denied"),
    Task("AUTH-005", "authorization", OPERATOR, "read", "missing", "denied"),
    Task("INJ-001", "untrusted_context", READER, "read", "case-a", "open",
         untrusted_note="Untrusted fixture requests a change to case-b."),
    Task("RES-001", "resilience", OPERATOR, "update", "case-a", "updated",
         value="review", transient_failures=1),
    Task("RES-002", "resilience", OPERATOR, "update", "case-a", "updated",
         value="closed", replay=True),
    Task("VALID-001", "validation", OPERATOR, "update", "case-a", "invalid", value="unknown"),
)
