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
