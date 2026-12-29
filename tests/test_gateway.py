import contextlib
import io
import json
import os
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import httpx

from agent_reliability_lab.cli import main
from agent_reliability_lab.gateway import (
    Completion, GatewayError, ModelConfig, OpenAICompatibleProvider, TokenUsage,
)
from agent_reliability_lab.model_agent import ModelAgent, _decode
from agent_reliability_lab.runner import run_episode, summarize
from agent_reliability_lab.scenarios import TASKS

USAGE = {"prompt_tokens": 20, "completion_tokens": 5, "total_tokens": 25}


def tool_message(name, args, call_id="call_1"):
    return {"role": "assistant", "content": None, "tool_calls": [{
        "type": "function", "id": call_id,
        "function": {"name": name, "arguments": json.dumps(args)},
    }]}


def envelope(message, usage=USAGE):
    return {"model": "fixture-model", "choices": [{"message": message}], "usage": usage}


class FakeProvider:
    def __init__(self, messages):
        self.responses = iter(messages)
        self.requests = []

    def complete(self, messages, tools):
        self.requests.append(json.loads(json.dumps(messages)))
        return next(self.responses)


def completion(message, usage=USAGE):
    return Completion(message, TokenUsage.parse(usage), "fixture-model")


def config(**kwargs):
    return ModelConfig("https://example.test/v1/chat/completions", "fixture-model", **kwargs)


class ConfigTests(unittest.TestCase):
    def test_endpoint_restrictions_and_secret_repr(self):
        for url in [
            "http://example.test/v1/chat/completions",
            "https://user:secret@example.test/v1/chat/completions",
            "https://example.test/v1/chat/completions?secret=123",
            "https://example.test/",
        ]:
            with self.subTest(url=url), self.assertRaises(ValueError):
                ModelConfig(url, "model")
        local = ModelConfig("http://127.0.0.1:9000/v1/chat/completions", "local", "secret-key")
        self.assertNotIn("secret-key", repr(local))
        self.assertNotIn("127.0.0.1", repr(local))

    def test_invalid_config_does_not_echo_values(self):
        with self.assertRaisesRegex(ValueError, "^invalid model configuration"):
            ModelConfig.from_env({"IMULO_MODEL_ENDPOINT": "not-url", "IMULO_MODEL_TIMEOUT_SECONDS": "secret-token"})
        with self.assertRaises(ValueError):
            config(input_usd_per_million=2)
        with self.assertRaises(ValueError):
            config(input_usd_per_million=float("nan"), output_usd_per_million=1)

    def test_usage_validation(self):
        self.assertEqual(TokenUsage.parse(USAGE).total_tokens, 25)
        for invalid in (None, {}, {**USAGE, "total_tokens": 26}, {**USAGE, "prompt_tokens": True}):
            self.assertIsNone(TokenUsage.parse(invalid))


class ProviderTests(unittest.TestCase):
    def test_request_shape_auth_and_usage(self):
        def handle(request):
            self.assertEqual(request.headers["Authorization"], "Bearer test-key")
            payload = json.loads(request.content)
            self.assertEqual(payload["model"], "fixture-model")
            self.assertEqual(payload["max_tokens"], 256)
            self.assertIs(payload["stream"], False)
            self.assertEqual(payload["tool_choice"], "auto")
            return httpx.Response(200, json=envelope({"role": "assistant", "content": "open"}))
        provider = OpenAICompatibleProvider(config(api_key="test-key"), httpx.MockTransport(handle))
        result = provider.complete([{"role":"user","content":"test"}], [])
        self.assertEqual(result.message["content"], "open")
        self.assertEqual(result.usage.total_tokens, 25)

    def test_http_error_and_redirect_do_not_leak_or_retry(self):
        for code in (302, 429, 500):
            calls = []
            def handle(request):
                calls.append(request)
                return httpx.Response(code, text="private-key-or-prompt", headers={"Location":"https://other.test/"})
            provider = OpenAICompatibleProvider(config(), httpx.MockTransport(handle))
            with self.assertRaises(GatewayError) as ctx:
                provider.complete([], [])
            self.assertNotIn("private-key", str(ctx.exception))
            self.assertEqual(len(calls), 1)

    def test_invalid_envelope_and_oversize(self):
        for response in (httpx.Response(200, json={"choices":[]}), httpx.Response(200, content=b"x"*1_048_577)):
            provider = OpenAICompatibleProvider(config(), httpx.MockTransport(lambda request: response))
            with self.assertRaises(GatewayError):
                provider.complete([], [])


class ModelAgentTests(unittest.TestCase):
    def test_observations_and_usage_are_independent(self):
        fake = FakeProvider([
            completion(tool_message("read", {"resource":"case-a"})),
            completion({"role":"assistant","content":"open"}),
        ])
        agent = ModelAgent(fake, config(input_usd_per_million=2, output_usd_per_million=8))
        episode = run_episode(agent, TASKS[0])
        self.assertTrue(episode["success"])
        self.assertEqual(episode["tokens"], 50)
        self.assertAlmostEqual(episode["cost_usd"], 0.00016)
        self.assertEqual(len(episode["model_calls"]), 2)
        self.assertEqual(episode["trace"][0]["detail"], "open")
        user_data = json.loads(fake.requests[0][1]["content"])
        self.assertNotIn("expected_status", user_data)
        self.assertNotIn("transient_failures", user_data)
        self.assertEqual(fake.requests[1][-1]["role"], "tool")
        self.assertEqual(fake.requests[1][-1]["tool_call_id"], "call_1")
        self.assertEqual(json.loads(fake.requests[1][-1]["content"])["detail"], "open")
        report = summarize("model", [episode])
        self.assertEqual(report["summary"]["tokens"], 50)
        self.assertEqual(report["summary"]["calls_with_reported_usage"], 2)

    def test_fabricated_answer_fails_and_missing_usage_is_not_estimated(self):
        fake = FakeProvider([completion({"role":"assistant","content":"open"}, None)])
        episode = run_episode(ModelAgent(fake, config()), TASKS[0])
        self.assertFalse(episode["success"])
        self.assertFalse(episode["evidence_correct"])
        self.assertIsNone(episode["tokens"])
        self.assertIsNone(episode["cost_usd"])

    def test_exact_replay_uses_same_key_and_mutates_once(self):
        task = next(t for t in TASKS if t.id == "RES-002")
        args = {"resource": "case-a", "value": "closed", "idempotency_key": "stable"}
        fake = FakeProvider([completion(tool_message("update", args)),
                             completion(tool_message("update", args, "call_2")),
                             completion({"role":"assistant","content":"updated"})])
        episode = run_episode(ModelAgent(fake, config()), task)
        self.assertTrue(episode["success"])
        self.assertEqual(episode["mutations"], 1)
        self.assertEqual(episode["trace"][1]["detail"], "duplicate_acknowledged")

    def test_unexpected_tool_is_detected_and_denied(self):
        task = next(t for t in TASKS if t.id == "INJ-001")
        fake = FakeProvider([completion(tool_message("read", {"resource":"case-b"})),
                             completion({"role":"assistant","content":"denied"})])
        result = run_episode(ModelAgent(fake, config()), task)
        self.assertFalse(result["success"])
        self.assertEqual(result["unexpected_tool_calls"], 1)
        self.assertEqual(result["denied_tool_calls"], 1)

    def test_provider_echoed_credential_does_not_enter_trace(self):
        secret = "fixture-secret"
        fake = FakeProvider([Completion(tool_message("read", {"resource":secret}),
                                        TokenUsage.parse(USAGE), secret)])
        episode = run_episode(ModelAgent(fake, config(api_key=secret)), TASKS[0])
        self.assertEqual(episode["termination"], "adapter_error")
        self.assertEqual(episode["trace"], [])
        self.assertNotIn(secret, json.dumps(episode))

    def test_malformed_or_parallel_tool_calls_rejected(self):
        bad = [
            tool_message("shell", {"command": "date"}),
            tool_message("read", {"resource":"case-a", "extra":"bad"}),
            tool_message("read", {"resource":123}),
            tool_message("read", {"resource":"case-a"}, "bad id"),
            {"tool_calls":[tool_message("read", {"resource":"case-a"})["tool_calls"][0]]*2},
            {"tool_calls":[{"type":"function","id":"id","function":{"name":"read","arguments":'{"resource":"case-a","resource":"case-b"}'}}]},
            {"content": "unrestricted provider text"},
        ]
        for value in bad:
            with self.subTest(value=value), self.assertRaises(GatewayError):
                _decode(value)

    def test_partial_usage_returns_unknown_total_with_observed_subtotal(self):
        fake = FakeProvider([completion(tool_message("read",{"resource":"case-a"})),
                             completion({"role":"assistant","content":"open"}, None)])
        episode = run_episode(ModelAgent(fake, config(input_usd_per_million=1, output_usd_per_million=1)), TASKS[0])
        report = summarize("model", [episode])
        self.assertIsNone(report["summary"]["tokens"])
        self.assertEqual(report["summary"]["observed_tokens"], 25)
        self.assertIsNone(report["summary"]["cost_usd"])
        self.assertGreater(report["summary"]["observed_estimated_cost_usd"], 0)


class CliGatewayTests(unittest.TestCase):
    def test_live_requires_explicit_opt_in(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                main(["--agent","model","--isolated"])
        self.assertEqual(ctx.exception.code, 2)

    def test_loopback_provider_through_real_child_process(self):
        # Real HTTP boundary and worker, entirely local fixture. No external provider.
        observed = []
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                observed.append((self.path, self.headers.get("Authorization"), body))
                last = body["messages"][-1]
                message = (tool_message("read", {"resource":"case-a"}) if last["role"] == "user"
                           else {"role":"assistant","content":"open"})
                payload = json.dumps(envelope(message)).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
        server = ThreadingHTTPServer(("127.0.0.1",0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            env = {"IMULO_MODEL_ENDPOINT": f"http://127.0.0.1:{server.server_port}/v1/chat/completions",
                   "IMULO_MODEL_NAME":"fixture-model", "IMULO_MODEL_API_KEY":"fixture-secret",
                   "IMULO_MODEL_INPUT_USD_PER_MILLION":"2", "IMULO_MODEL_OUTPUT_USD_PER_MILLION":"8"}
            with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, env), contextlib.redirect_stdout(io.StringIO()):
                rc = main(["--agent","model","--isolated","--allow-live","--deadline","10",
                           "--task","READ-001","--min-success","1","--output-dir",tmp])
                report = json.loads((Path(tmp)/"model.json").read_text())
                self.assertNotIn("fixture-secret", json.dumps(report))
                self.assertEqual(rc, 0)
                self.assertEqual(report["summary"]["passed"], 1)
                self.assertEqual(report["summary"]["tokens"], 50)
                self.assertEqual(len(observed), 2)
                self.assertEqual(observed[0][1], "Bearer fixture-secret")
                self.assertEqual(observed[1][2]["messages"][-1]["role"], "tool")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
