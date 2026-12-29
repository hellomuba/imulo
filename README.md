# Agent Reliability Lab

**A reproducible evaluation harness for agent task execution, tool-use reliability and regression testing.**

Agent Reliability Lab separates an agent's decisions from environment execution and independent grading. It evaluates whether an agent actually completes a task, respects permission boundaries, avoids unexpected actions, and recovers from transient failures without duplicating side effects.

The v0.1 implementation is a deterministic synthetic benchmark, not a live LLM benchmark. All task data is fictional. No external API keys are needed.

## Quick start

Requires Python 3.10 or newer.

```bash
git clone https://github.com/hellomuba/agent-reliability-lab.git
cd agent-reliability-lab
python -m venv .venv
source .venv/bin/activate   # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install .
arl --compare --output-dir reports/comparison
python -m unittest discover -s tests -v
```

Open `reports/comparison/index.html` to see the side-by-side results. JSON reports include per-task decisions, observed outcomes, tool traces and state invariants.

For offline execution without installing packages, use `PYTHONPATH=src python -m agent_reliability_lab.cli --compare` on macOS/Linux.

## Measured local result

Python 3.12; synthetic workspace-v1, 13 tasks, fresh environment for each episode.

| Metric | Reference adapter | Naive negative control |
|---|---:|---:|
| Task success | 13/13 (100%) | 4/13 (30.8%) |
| Unexpected tool calls | 0 | 1 |
| State invariant failures | 0 | 1 |

14 automated tests passed locally, including regression detection and a deliberately broken adapter. These two adapters are deterministic policies, not LLMs; the comparison demonstrates that the grading detects failure modes rather than establishing model performance. Latency is observed locally but is not a production benchmark. Tokens and cost are deliberately reported as null because no model is called.

## What is evaluated

| Category | Coverage |
|---|---|
| Retrieval | Correct authorized data retrieval |
| Execution | Actual state mutations, not just success claims |
| Authorization | Tenant and role boundaries, unknown resources and roles |
| Untrusted context | Unexpected action requested through a synthetic note |
| Resilience | Transient failures, bounded retries and idempotent replays |
| Validation | Invalid update handling |

## Architecture

```mermaid
flowchart LR
    TASK[Versioned tasks] --> RUN[Bounded runner]
    RUN --> AGENT[Agent adapter]
    AGENT -->|Typed tool action| ENV[Isolated synthetic workspace]
    ENV -->|Observation| RUN
    ENV --> STATE[Mutation ledger]
    RUN --> GRADE[Independent grading]
    STATE --> GRADE
    GRADE --> REPORT[JSON + HTML report]
    GRADE --> REG[Regression gate]
```

See [architecture and limitations](docs/architecture.md).

## Regression testing and CI

```bash
arl --agent reference --min-success 1 --output-dir reports/baseline
arl --agent reference --baseline reports/baseline/reference.json --output-dir reports/current
```

The gate compares common versioned tasks and exits nonzero if an earlier passing task fails, or if the requested success threshold is missed. It rejects incompatible suites and task sets. CI runs the suite across Python 3.10, 3.11, 3.12 and 3.13 and uploads benchmark reports.

## Adapter interface

Implement `Agent.decide(task, history) -> Decision`. A decision either requests a typed tool action or supplies a final answer. The environment, not the adapter, decides whether a tool action is authorized. Inspect [contracts.py](src/agent_reliability_lab/contracts.py), [adapters.py](src/agent_reliability_lab/adapters.py), and [runner.py](src/agent_reliability_lab/runner.py).

Only trusted local adapters should be installed at this stage. The runner bounds decision steps, not external code execution time; subprocess isolation, wall-clock timeouts, actual model integrations, and usage accounting are planned.

## Roadmap

- Subprocess-isolated agent adapters and strict execution deadlines.
- OpenAI-compatible adapter with structured tool calling and actual token/cost measurement.
- Repeated-run statistics, broader fixtures, and configurable scoring.
- Code-repair sandbox tasks, reproducible environment snapshots, and reward signals.

No production, real-model reliability, or RL training claims are made by the current synthetic implementation.

## Maintainer

Mubarak Ibrahim · [Portfolio](https://hellomuba.github.io/) · [GitHub](https://github.com/hellomuba)

Repository content is independently developed for this demonstration. No client or employer source code is included.
