# Architecture and evaluation design

```mermaid
flowchart LR
    T[Versioned synthetic tasks] --> R[Bounded episode runner]
    R --> A[Agent adapter]
    A -->|Typed action| E[Per-episode workspace]
    E -->|Observation| R
    E --> S[State and mutation ledger]
    R --> G[Independent task grader]
    S --> G
    G --> M[Metrics and traces]
    M --> J[JSON reports]
    M --> H[Static HTML report]
    M --> C[Regression gate]
```

## Principles

- Agent and execution environment have a narrow adapter contract.
- The environment owns identity, access decisions, state and idempotency.
- Every episode starts with a fresh workspace. No shared state across tests.
- Grading checks actual mutations and observed tool results, not only the adapter's final answer.
- Expected denials can be legitimate task outcomes. Unexpected calls are tracked independently.
- Each decision consumes one step from a bounded budget. Adapter exceptions are recorded without exception text.
- The two included adapters are deterministic reference and negative-control policies, not model implementations.

## Limitations and next steps

The in-memory environment is not a security sandbox for untrusted arbitrary code. Only trusted, installed adapters should be used. The runner caps decisions, not wall-clock time; a blocking adapter can hang. Live adapter support requires isolated workers, cancellation, strict timeouts, model usage accounting and explicit credential management. No live model, cloud performance or RL training claims are made.

Next: add a subprocess-isolated adapter contract, a controlled OpenAI-compatible model adapter, tool schemas, task fixtures from real codebase repair cases with permission, and multi-run statistical evaluation.

## Imulo 0.2 additions

The existing benchmark runner remains the grading authority. The server and optional isolated CLI execution invoke a private worker module through a fresh subprocess for every built-in task, with a two-second default wall-clock deadline (including process startup). A timeout kills and waits for the direct child via Python's subprocess API; it produces a failed episode with unknown state/evidence fields, not a fabricated result. This does not confine filesystem/network access or guarantee termination of descendants from untrusted programs. Only bundled trusted policies are exposed.

The evidence-v2 grader requires a relevant successful observation or a justified refusal instead of treating any target tool call as proof. Reports include the grading version; comparisons reject incompatible versions or suites. Legacy baselines must be regenerated.

Run reports are persisted in SQLite with WAL mode and parameterized queries. Completed runs have immutable UUIDs; no update or delete API is exposed. The local API permits one evaluation at a time per application instance. A gate checks the selected minimum success, previous passing tasks, unexpected calls, state violations and unverified worker outcomes. Failed evaluations are still stored as evidence.

The same-origin console uses native browser APIs and renders API-provided strings with textContent. The service restricts Host headers and requires JSON for run submissions. It does not authenticate callers or provide tenant isolation. It is intended for a single developer on localhost; no public deployment is supported.

The original static benchmark report in docs/benchmark-report.html is a legacy snapshot of v0.1; it is not a live dashboard.
