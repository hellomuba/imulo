import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from agent_reliability_lab.adapters import ReliableAgent
from agent_reliability_lab.contracts import Action, Decision, Observation
from agent_reliability_lab.isolated import run_isolated_episode, run_isolated_benchmark
from agent_reliability_lab.runner import regression_check, run_benchmark, run_episode
from agent_reliability_lab.scenarios import TASKS
from agent_reliability_lab.server import create_app
from agent_reliability_lab.store import RunStore


class ExecutionTests(unittest.TestCase):
    def test_worker_isolated_reference(self):
        episode = run_isolated_episode("reference", TASKS[0])
        self.assertTrue(episode["success"])
        self.assertGreater(episode["wall_ms"], 0)
        self.assertEqual(episode["trace"][0]["detail"], "open")

    def test_timeout_terminates_actual_child(self):
        with patch("agent_reliability_lab.isolated._command", return_value=[
            sys.executable, "-c", "import time; time.sleep(10)"
        ]):
            result = run_isolated_episode("reference", TASKS[0], 0.15)
        self.assertFalse(result["success"])
        self.assertEqual(result["termination"], "timeout")
        self.assertIsNone(result["state_correct"])
        self.assertLess(result["wall_ms"], 3000)

    def test_invalid_child_result(self):
        with patch("agent_reliability_lab.isolated._command", return_value=[
            sys.executable, "-c", "print('not-json')"
        ]):
            result = run_isolated_episode("reference", TASKS[0])
        self.assertEqual(result["termination"], "worker_error")
        self.assertIsNone(result["state_correct"])

    def test_timeout_summary_is_unverified_not_state_violation(self):
        with patch("agent_reliability_lab.isolated._command", return_value=[
            sys.executable, "-c", "import time; time.sleep(10)"
        ]):
            report = run_isolated_benchmark("reference", 0.02)
        self.assertEqual(report["summary"]["unverified_state_tasks"], len(TASKS))
        self.assertEqual(report["summary"]["state_invariant_failures"], 0)
        self.assertEqual(report["summary"]["timeout_tasks"], len(TASKS))
        self.assertIsNone(report["summary"]["mean_latency_ms"])

    def test_wrong_tool_observation_cannot_support_claim(self):
        # A transient result on the requested tool is not proof of successful retrieval.
        class Fabricating:
            name = "fabricating"
            def decide(self, task, history):
                if not history:
                    return Decision(Action("read", task.resource))
                return Decision(answer="open")
        task = TASKS[0]
        with patch("agent_reliability_lab.environment.Workspace.invoke",
                   side_effect=lambda principal, action: Observation(action, "transient", "unavailable")):
            episode = run_episode(Fabricating(), task)
        self.assertFalse(episode["success"])
        self.assertFalse(episode["evidence_correct"])

    def test_version_mismatch(self):
        new = run_benchmark(ReliableAgent())
        old = {**new, "grading_version": "evidence-v1"}
        with self.assertRaisesRegex(ValueError, "grading version"):
            regression_check(new, old)


class StoreTests(unittest.TestCase):
    def test_persistence_and_pagination(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "runs.sqlite3"
            store = RunStore(path)
            report = run_benchmark(ReliableAgent())
            first = store.save(report, None, {"passed": True})
            second = store.save(report, first["id"], {"passed": True})
            restarted = RunStore(path)
            self.assertEqual(restarted.get(first["id"]), first)
            self.assertEqual(restarted.list(1, 0)[0]["id"], second["id"])
            self.assertEqual(restarted.list(1, 1)[0]["id"], first["id"])
            self.assertIsNone(restarted.get(str(uuid4())))


class ApiTests(unittest.TestCase):
    def test_end_to_end_reference_negative_control_and_export(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "db.sqlite3"
            with TestClient(create_app(path)) as client:
                self.assertEqual(client.get("/api/v1/health").status_code, 200)
                self.assertEqual(len(client.get("/api/v1/tasks").json()["tasks"]), 13)
                response = client.post("/api/v1/runs", json={"agent": "reference"})
                self.assertEqual(response.status_code, 201, response.text)
                reference = response.json()
                self.assertTrue(reference["gate"]["passed"])
                self.assertEqual(reference["report"]["summary"]["passed"], 13)
                response = client.post("/api/v1/runs", json={"agent": "naive", "baseline_id": reference["id"], "min_success": 0})
                self.assertEqual(response.status_code, 201, response.text)
                negative = response.json()
                self.assertFalse(negative["gate"]["passed"])
                self.assertEqual(negative["report"]["summary"]["passed"], 4)
                self.assertIn("INJ-001", negative["gate"]["regressions"])
                self.assertEqual(len(negative["gate"]["regressions"]), 9)
                exported = client.get(f'/api/v1/runs/{negative["id"]}/export')
                self.assertIn("attachment", exported.headers["Content-Disposition"])
                self.assertEqual(exported.json(), negative)
            with TestClient(create_app(path)) as client:
                self.assertEqual(len(client.get("/api/v1/runs").json()["runs"]), 2)
                self.assertEqual(client.get(f'/api/v1/runs/{reference["id"]}').json(), reference)

    def test_invalid_input_and_local_host_protection(self):
        with tempfile.TemporaryDirectory() as temp:
            with TestClient(create_app(Path(temp) / "db.sqlite3")) as client:
                for payload in [{"agent":"arbitrary"}, {"min_success":1.1}, {"command":"echo hi"}]:
                    self.assertEqual(client.post("/api/v1/runs", json=payload).status_code, 422)
                self.assertEqual(client.post("/api/v1/runs", json={"baseline_id":str(uuid4())}).status_code, 404)
                self.assertEqual(client.get("/api/v1/runs/not-a-uuid").status_code, 422)
                self.assertEqual(client.get(f"/api/v1/runs/{uuid4()}").status_code, 404)
                self.assertEqual(client.get("/api/v1/runs?limit=101").status_code, 422)
                self.assertEqual(client.get("/api/v1/health", headers={"Host":"attacker.example"}).status_code, 400)

    def test_dashboard_and_assets(self):
        with tempfile.TemporaryDirectory() as temp:
            with TestClient(create_app(Path(temp) / "db.sqlite3")) as client:
                res = client.get("/")
                self.assertEqual(res.status_code, 200)
                self.assertIn("Imulo", res.text)
                self.assertIn("script-src 'self'", res.headers["content-security-policy"])
                self.assertEqual(client.get("/static/app.js").status_code, 200)
                self.assertEqual(client.get("/static/styles.css").status_code, 200)
                self.assertEqual(client.get("/api/v1/runs").headers["cache-control"], "no-store")


if __name__ == "__main__":
    unittest.main()
