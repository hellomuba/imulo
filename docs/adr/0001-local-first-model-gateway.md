# ADR 0001: Separate model decisions, execution and evaluation

**Status:** Accepted for the local development milestone.

## Context

A model producing a plausible final answer is not evidence that a task was executed correctly. Model providers can also fail, omit usage, return malformed tool calls or incur cost even when a worker times out. An unauthenticated developer dashboard must not initiate billable actions by accident.

## Decision

- Keep the deterministic reference and negative controls as reproducible fixtures.
- Add a provider contract and one configurable HTTP implementation using a narrowly defined tool-call protocol.
- Require explicit CLI opt-in, an isolated worker, a bounded decision count, and a total deadline for external calls.
- Send fictional task information but not the grading rubric. Let the workspace, not the provider, authorize actions and track mutations.
- Do not automatically retry provider requests or follow redirects.
- Report provider-reported token usage and operator-estimated cost separately; retain null for incomplete totals.
- Keep the dashboard offline-only until caller identity, durable queueing, and cost budgets exist.

## Tradeoffs

The current design does not provide general API compatibility, high-throughput asynchronous routing or a fallback strategy. A subprocess is a time boundary for bundled adapters, not a hardened runtime sandbox. SQLite and synchronous FastAPI serve the single-developer workflow; a future control plane can move to PostgreSQL, durable workers and a React/Next.js frontend when those requirements justify the operational complexity.

## Verification

The test suite includes a real worker process calling a loopback HTTP fixture, protocol validation, missing usage, error redaction, denied cross-tenant action, idempotent replay, and baseline regression tests. No live model quality claim is implied by these tests.
