"""Provider-independent completion boundary and an opt-in HTTP implementation."""
from __future__ import annotations

import json
import math
import os
import re
from dataclasses import dataclass, field
from typing import Mapping, Protocol
from urllib.parse import urlsplit


class GatewayError(RuntimeError):
    """Sanitized provider/protocol failure; never embeds upstream text."""


@dataclass(frozen=True)
class ModelConfig:
    endpoint: str = field(repr=False)
    model: str
    api_key: str = field(default="", repr=False)
    timeout_seconds: float = 10.0
    max_output_tokens: int = 256
    input_usd_per_million: float | None = None
    output_usd_per_million: float | None = None

    def __post_init__(self):
        parsed = urlsplit(self.endpoint)
        local = parsed.hostname in {"localhost", "127.0.0.1", "::1"}
        if not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("model endpoint must be an absolute URL without credentials, query or fragment")
        if parsed.scheme != "https" and not (parsed.scheme == "http" and local):
            raise ValueError("model endpoint requires HTTPS (HTTP allowed on loopback)")
        if not parsed.path.rstrip("/").endswith("/chat/completions"):
            raise ValueError("model endpoint must identify /chat/completions")
        if not self.model.strip() or len(self.model) > 200:
            raise ValueError("a model identifier is required (maximum 200 characters)")
        if not 0.1 <= self.timeout_seconds <= 20:
            raise ValueError("model request timeout must be between 0.1 and 20 seconds")
        if not 1 <= self.max_output_tokens <= 2048:
            raise ValueError("model output token limit must be between 1 and 2048")
        rates = (self.input_usd_per_million, self.output_usd_per_million)
        if (rates[0] is None) != (rates[1] is None):
            raise ValueError("set both token prices or neither")
        if any(rate is not None and (not math.isfinite(rate) or rate < 0 or rate > 100000) for rate in rates):
            raise ValueError("token prices must be finite nonnegative numbers no greater than 100000")

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> ModelConfig:
        env = os.environ if environ is None else environ
        def optional_rate(name: str) -> float | None:
            value = env.get(name, "").strip()
            return float(value) if value else None
        try:
            return cls(
                endpoint=env.get("IMULO_MODEL_ENDPOINT", ""),
                model=env.get("IMULO_MODEL_NAME", ""),
                api_key=env.get("IMULO_MODEL_API_KEY", ""),
                timeout_seconds=float(env.get("IMULO_MODEL_TIMEOUT_SECONDS", "10")),
                max_output_tokens=int(env.get("IMULO_MODEL_MAX_OUTPUT_TOKENS", "256")),
                input_usd_per_million=optional_rate("IMULO_MODEL_INPUT_USD_PER_MILLION"),
                output_usd_per_million=optional_rate("IMULO_MODEL_OUTPUT_USD_PER_MILLION"),
            )
        except (ValueError, OverflowError) as exc:
            # Validation text from malformed user-provided floats/URLs can
            # contain the original input. Do not propagate configuration data.
            raise ValueError("invalid model configuration; check the documented IMULO_MODEL_* settings") from exc


@dataclass(frozen=True)
class TokenUsage:
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int

    @classmethod
    def parse(cls, raw) -> TokenUsage | None:
        if not isinstance(raw, dict):
            return None
        values = [raw.get(key) for key in ("prompt_tokens", "completion_tokens", "total_tokens")]
        if any(type(value) is not int or not 0 <= value <= 100_000_000 for value in values):
            return None
        if values[0] + values[1] != values[2]:
            return None
        return cls(*values)

    def estimate_cost(self, config: ModelConfig) -> float | None:
        if config.input_usd_per_million is None or config.output_usd_per_million is None:
            return None
        return (self.prompt_tokens * config.input_usd_per_million
                + self.completion_tokens * config.output_usd_per_million) / 1_000_000


@dataclass(frozen=True)
class Completion:
    message: dict
    usage: TokenUsage | None
    model: str


class CompletionProvider(Protocol):
    def complete(self, messages: list[dict], tools: list[dict]) -> Completion:
        """Return one structured assistant message and optional reported usage."""
        ...


_MODEL_RE = re.compile(r"^[a-zA-Z0-9_.:/\-]{1,200}$")


class OpenAICompatibleProvider:
    """Minimal chat-completions client. No automatic retries or redirects."""

    def __init__(self, config: ModelConfig, transport=None):
        self.config = config
        self.transport = transport

    def complete(self, messages: list[dict], tools: list[dict]) -> Completion:
        try:
            import httpx
        except ImportError:
            raise GatewayError("install the model extra to enable provider calls") from None

        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if self.config.api_key:
            headers["Authorization"] = "Bearer " + self.config.api_key
        payload = {
            "model": self.config.model, "messages": messages,
            "tools": tools, "tool_choice": "auto",
            "max_tokens": self.config.max_output_tokens,
            "stream": False,
        }
        try:
            with httpx.Client(timeout=self.config.timeout_seconds, transport=self.transport,
                              follow_redirects=False, trust_env=False) as client:
                with client.stream("POST", self.config.endpoint, headers=headers, json=payload) as response:
                    if response.status_code != 200:
                        raise GatewayError("provider returned a non-success HTTP status")
                    body = bytearray()
                    for chunk in response.iter_bytes():
                        body.extend(chunk)
                        if len(body) > 1_048_576:
                            raise GatewayError("provider response exceeded the size limit")
            raw = json.loads(body)
        except (httpx.HTTPError, ValueError, UnicodeError):
            raise GatewayError("provider request or response failed") from None
        try:
            choices = raw["choices"]
            if not isinstance(choices, list) or len(choices) != 1:
                raise TypeError
            message = choices[0]["message"]
            if not isinstance(message, dict) or message.get("role") != "assistant":
                raise TypeError
        except (KeyError, IndexError, TypeError):
            raise GatewayError("provider returned an invalid completion envelope") from None
        actual = raw.get("model")
        actual_model = actual if isinstance(actual, str) and _MODEL_RE.fullmatch(actual) else self.config.model
        return Completion(message=message, usage=TokenUsage.parse(raw.get("usage")), model=actual_model)
