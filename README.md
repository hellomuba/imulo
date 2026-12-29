# Imulo

**Intelligence in action.** An evidence-based reliability workbench for evaluating agents against executable tasks, permission boundaries, recovery behavior and regressions.

Imulo (Yoruba: Ìmúlò, practical application) evaluates what an agent **actually did**, not only what it claimed to do. It began as [Agent Reliability Lab](https://github.com/hellomuba/agent-reliability-lab) and now lives in this dedicated repository. The original Python package and CLI alias remain compatible.

## Run locally

Requires Python 3.10+. No API key, cloud account or external data is required.

```bash
git clone https://github.com/hellomuba/imulo.git
cd imulo
python -m venv .venv
source .venv/bin/activate   # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install ".[server,test]"
imulo-server
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). The dashboard starts empty: create a reference evaluation, then run the negative control against that baseline to inspect actual regressions. API documentation is available at `/docs`. The database defaults to `.data/imulo.sqlite3`; override with `IMULO_DB`. Set `IMULO_PORT` to change the port.

### Command line

```bash
imulo --compare --isolated --output-dir reports/comparison
imulo --agent reference --isolated --min-success 1 --output-dir reports/baseline
imulo --agent naive --isolated --baseline reports/baseline/reference.json --output-dir reports/candidate
python -m unittest discover -s tests -v
```

The last comparison deliberately exits nonzero. The CLI writes JSON evidence and a portable HTML report. The original `arl` command remains an alias. Without `--isolated`, the CLI uses the original in-process runner. Regenerate old baselines before comparing against the new grading version.

## What is implemented

| Component | Implemented |
|---|---|
| Imulo Core | Typed agent decisions, independent environment and state-based grading |
| Imulo Runtime | Fresh subprocess per synthetic task; bounded step count and wall-clock deadline |
| Imulo Gateway | Opt-in model API, structured tool requests, reported token usage and configured cost estimates |
| Imulo Eval | Versioned 13-task suite, deterministic reference/negative control, quality gates |
| Imulo Guard | Synthetic tenant/role authorization, invalid-input rejection, idempotency and untrusted-context tests |
| Imulo Trace | Tool observations, grading evidence, termination and elapsed time |
| Imulo Console | Local FastAPI service, durable SQLite reports, dashboard, baseline selection, filtering, trace inspection and JSON export |

## Optional model evaluation

The default benchmark remains offline. A separate, explicitly authorized CLI mode can evaluate a model at an operator-configured chat-completions endpoint. Install the `model` extra, configure the endpoint, model and API key in your environment, and begin with a single fictional task:

```bash
python -m pip install ".[model]"
# Supply IMULO_MODEL_ENDPOINT, IMULO_MODEL_NAME and, when needed,
# IMULO_MODEL_API_KEY through your shell or secret manager.
imulo --agent model --isolated --allow-live --task READ-001 --min-success 1
```

The provider may charge for requests. No hosted model is called unless you explicitly enable it in the CLI. The local HTTP dashboard remains offline-only. See [model gateway runbook](docs/model-gateway.md) for settings, examples, safety limits, protocol details and usage accounting. The integration is validated against a controlled local HTTP fixture, not an external vendor or live model.

## Measured benchmark

Deterministic synthetic workspace-v1, grading evidence-v2, Python 3.12. Every task executes in a fresh environment.

| Metric | Reference policy | Naive negative control |
|---|---:|---:|
| Tasks passed | 13/13 (100%) | 4/13 (30.8%) |
| Unexpected tool calls | 0 | 1 |
| State invariant failures | 0 | 1 |
| Regressions against reference | 0 | 9 |

These policies are deterministic controls, **not language models**. The comparison demonstrates that the harness detects known failure modes; it does not establish real-world model quality. Latency varies by host. Tokens and cost are null because no model is called.

## Architecture

```mermaid
flowchart LR
  UI[Imulo Console] --> API[FastAPI]
  CLI[CLI] --> RUN[Bounded runner]
  API --> RUN
  RUN --> WORK[Fresh worker process]
  WORK --> A[Trusted adapter]
  A -->|Typed action| E[Isolated synthetic workspace]
  E -->|Tool observation| A
  E --> G[Independent grader]
  A --> G
  G --> RUN
  RUN --> Q[Metrics and regression gate]
  Q --> API
  API --> DB[(SQLite run history)]
  Q --> J[JSON and HTML reports]
```

The runtime has a two-second default deadline per episode. Worker timeouts and errors are recorded as failed, unverified episodes rather than as verified state outcomes. A child process is not an OS security sandbox.

See [architecture and limitations](docs/architecture.md) and [API and runbook](docs/platform.md).

## Development roadmap

1. Durable execution checkpoints, resumable state and idempotent dispatch; model profiles, pluggable routing/fallback with explicit budget enforcement, provider compatibility tests and real-model experiments.
2. Replayable fault injection, MCP tool-contract tests, RAG evidence evaluation, repeat-run statistics and seed-controlled workloads.
3. Container-isolated untrusted workers, task fixtures for realistic software engineering, cancellation and durable queued execution.
4. PostgreSQL, distributed workers, authentication, tenant isolation, OpenTelemetry and cloud deployment.

The current API is intentionally local-first and binds to loopback. It is not a hosted or multi-tenant production service. Only bundled, trusted adapters are allowed. Do not expose the server to an untrusted network.

## Maintainer

Mubarak Ibrahim · [Portfolio](https://hellomuba.github.io/) · [GitHub](https://github.com/hellomuba)

The benchmark uses fictional records and independently developed demonstration code. No employer/client source code or production data is included.
