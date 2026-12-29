# Model gateway

Imulo 0.3 adds an optional model-driven agent behind the same executable fictional workspace as the deterministic controls. The completion boundary is provider-neutral; the first implementation speaks a chat-completions-style HTTP protocol with native function tool calls.

## Configuration

Install:

```bash
python -m pip install ".[model]"
```

| Environment variable | Required | Meaning |
|---|---|---|
| IMULO_MODEL_ENDPOINT | Yes | Full HTTPS endpoint ending in /chat/completions. HTTP allowed only for localhost/loopback. |
| IMULO_MODEL_NAME | Yes | Provider-specific model identifier. |
| IMULO_MODEL_API_KEY | If required by provider | Bearer token, supplied outside the repository. |
| IMULO_MODEL_TIMEOUT_SECONDS | No | Per-I/O timeout, default 10, range 0.1–20 seconds. |
| IMULO_MODEL_MAX_OUTPUT_TOKENS | No | Requested output token cap per call, default 256, range 1–2048. |
| IMULO_MODEL_INPUT_USD_PER_MILLION | Optional | Operator-entered input-token price. Set both prices or neither. |
| IMULO_MODEL_OUTPUT_USD_PER_MILLION | Optional | Operator-entered output-token price. |

Ensure the endpoint implements chat completions, accepts tools and tool_choice, max_tokens, and returns exactly one assistant choice. Model identifiers and token prices vary by provider. No compatibility with a particular vendor/model has been established by these tests.

For a local compatible server, set the endpoint and model according to its own configuration, for example:

```bash
export IMULO_MODEL_ENDPOINT="http://127.0.0.1:11434/v1/chat/completions"
export IMULO_MODEL_NAME="<your-installed-tool-capable-model>"
imulo --agent model --isolated --allow-live --task READ-001 --min-success 1
```

An endpoint at a non-loopback address requires HTTPS. For hosted services, inject credentials through a secret manager or the environment; never commit them or pass them as CLI arguments. The exact URL is operator-controlled, not provided by an HTTP API request. Only synthetic records are sent.

## Comparison workflow

Create a matching baseline, then run a model candidate on the same subset:

```bash
imulo --agent reference --isolated --task READ-001 --output-dir reports/reference
imulo --agent model --isolated --allow-live --task READ-001 \
  --baseline reports/reference/reference.json --min-success 1 \
  --output-dir reports/model
```

Repeat `--task` to select additional tasks. Omitting it selects all 13. The default worker deadline is 30 seconds for the model adapter, two seconds for offline adapters; use `--deadline` to shorten it. Six decision steps per task impose an upper bound of 78 attempted provider calls for the full suite. This is **not** a monetary spending cap: actual billing and provider token behavior vary. No automatic provider retries or fallback are performed. Model-side retry of the fictional tool can require additional model decisions within this same bound.

## Protocol and grading

- The prompt includes objective, resource, requested value, principal and explicitly requested replay semantics. Expected status, hidden failure count and grading details are withheld.
- The model may request exactly one `read` or `update` tool per turn, or finish with an allowed bare status. Unknown tools, extra properties, duplicate JSON keys, invalid types, oversized arguments and parallel calls fail closed.
- A call is forwarded as a typed Action. The workspace authorizes or denies it, records mutations and returns a structured observation.
- The grader independently considers actual mutations, observations, unexpected actions, termination and replay behavior.
- Model text is not used as a command and is not executed. The adapter accepts only known status strings in final output.

## Accounting and failure semantics

Each completed model episode contains a model_calls array, with observed call outcome, model identifier, latency and reported usage. Prompts, authorization headers and raw upstream errors are not retained in the report. Tokens must be nonnegative integers and reconcile with the provider's total. Otherwise they remain unavailable.

Configured input/output token rates yield an **estimate**, not necessarily the final bill. If any call/episode has missing usage, the complete total is null. The observed token and estimated-cost subtotals represent only recorded, priced calls, not a guaranteed total. A worker timeout can lose its partial metrics; a provider can charge for work even when the client stops waiting.

## Current limitation

The provider-neutral interface is implemented and verified with simulated responses and a real loopback HTTP fixture. Live vendor benchmarking, provider-specific adapters, dynamic model routing, hard spend budgets, stored model-run dashboard support, durable workflow recovery and production isolation are separate future milestones.
