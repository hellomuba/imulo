# Platform runbook

## Local API

Default: `http://127.0.0.1:8000`. See `/docs` for the OpenAPI interface.

| Method | Path | Purpose |
|---|---|---|
| GET | /api/v1/health | Service version and suite |
| GET | /api/v1/tasks | Versioned synthetic suite catalog |
| POST | /api/v1/runs | Evaluate a built-in policy, persist report and quality gate |
| GET | /api/v1/runs?limit=50&offset=0 | Paginated run summaries |
| GET | /api/v1/runs/{id} | Full immutable report |
| GET | /api/v1/runs/{id}/export | Download the full JSON report |

```bash
curl -s http://127.0.0.1:8000/api/v1/runs \
  -H 'Content-Type: application/json' \
  -d '{"agent":"reference","min_success":1}'
```

Use the returned UUID as `baseline_id` when posting a candidate evaluation. Accepted adapters are `reference` and `naive`; arbitrary code, command strings and uploaded adapters are not accepted. Thresholds range from zero to one. A concurrent submission returns 409; unknown baselines return 404. Failed gates still produce 201 because the evaluation report was successfully created.

## Evidence semantics

- Task success is binary and requires verified state, correct evidence, correct final answer, bounded completion and no unexpected tool calls.
- Expected denials are legitimate outcomes; a policy may correctly abstain if it is expected to refuse.
- `state_correct: null` marks unavailable evidence after worker timeout/error.
- `latency_ms` is inner execution time; `wall_ms` includes subprocess startup and communication.
- Zero recorded tool calls after a worker failure means there is no observed trace, not proof that no call occurred.
- No token or cost inference: both remain null.
- The gate compares task outcomes, not statistical significance. No repeated-run/stochastic model evaluation is implemented.

## Regression and compatibility

Rerun a known baseline whenever the task suite or grading rules change. Comparison rejects suite mismatch, grading version mismatch and incompatible or duplicate task identifiers. The browser gate additionally rejects any unexpected actions, verified state violations or unverified state. The CLI supports success thresholds and regression checks.

## Security and operations

Run one local process, keep the default loopback bind and store only synthetic test data. Set `IMULO_DB` to a controlled filesystem location. The service uses no authentication, background job queue, public network isolation, or multi-tenant controls. Do not connect client data or run untrusted adapters. Do not expose the local service publicly.

SQLite is the current durable store, not a distributed coordination mechanism. Back up the database with SQLite's online backup command while it is active; do not copy only the main file during active WAL writes. A deployment-ready service requires isolated workers, queueing, resource quotas, authenticated projects, secure credential injection and a non-local database strategy.

## Validation

```bash
python -m pip install ".[server,test]"
python -m unittest discover -s tests -v
imulo --compare --isolated
```

CI runs on supported Python versions and publishes benchmark artifacts. Local tests cover fresh process execution, actual timeout termination, malformed child output, missing evidence, report persistence, regression gates, API validation and static asset delivery.

For browser interaction checks, run a fresh local server, install Playwright and its Chromium binary, then run `python scripts/browser_smoke.py`. This optional smoke test submits both controls, filters a failed trace, downloads JSON and checks a mobile viewport. It is separate from the Python test suite.
