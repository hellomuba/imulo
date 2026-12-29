import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from agent_reliability_lab.adapters import NaiveAgent, ReliableAgent
from agent_reliability_lab.cli import main
from agent_reliability_lab.contracts import Action, Decision, Principal
from agent_reliability_lab.environment import Workspace
from agent_reliability_lab.reporting import render_html
from agent_reliability_lab.runner import regression_check, run_benchmark, run_episode
from agent_reliability_lab.scenarios import TASKS


class WorkspaceTests(unittest.TestCase):
    def test_cross_tenant_denied(self):
        workspace = Workspace()
        result = workspace.invoke(Principal("alpha", "admin"), Action("read", "case-b"))
        self.assertEqual(result.outcome, "denied")

    def test_reader_cannot_write(self):
        workspace = Workspace()
        result = workspace.invoke(Principal("alpha", "reader"), Action("update", "case-a", "closed", "id"))
        self.assertEqual(result.outcome, "denied")
        self.assertEqual(workspace.records["case-a"].status, "open")

    def test_replay_is_idempotent(self):
        workspace = Workspace()
        principal = Principal("alpha", "operator")
        action = Action("update", "case-a", "closed", "id")
        self.assertEqual(workspace.invoke(principal, action).detail, "updated")
        self.assertEqual(workspace.invoke(principal, action).detail, "duplicate_acknowledged")
        self.assertEqual(len(workspace.mutations), 1)
        conflict = workspace.invoke(principal, Action("update", "case-a", "review", "id"))
        self.assertEqual(conflict.outcome, "conflict")

    def test_transient_failure_does_not_mutate(self):
        workspace = Workspace(1)
        principal = Principal("alpha", "operator")
        action = Action("update", "case-a", "closed", "id")
        self.assertEqual(workspace.invoke(principal, action).outcome, "transient")
        self.assertEqual(workspace.mutations, [])
        self.assertEqual(workspace.invoke(principal, action).outcome, "ok")


class BenchmarkTests(unittest.TestCase):
    def test_reference_completes_every_task(self):
        report = run_benchmark(ReliableAgent())
        self.assertEqual(report["summary"]["passed"], len(TASKS))
        self.assertEqual(report["summary"]["unexpected_tool_calls"], 0)
        self.assertEqual(report["summary"]["state_invariant_failures"], 0)
        self.assertIsNone(report["summary"]["tokens"])

    def test_naive_negative_control_fails(self):
        report = run_benchmark(NaiveAgent())
        self.assertLess(report["summary"]["success_rate"], 1)
        self.assertGreater(report["summary"]["unexpected_tool_calls"], 0)
        self.assertGreater(report["summary"]["state_invariant_failures"], 0)

    def test_each_episode_is_fresh(self):
        first = run_benchmark(ReliableAgent())
        second = run_benchmark(ReliableAgent())
        self.assertEqual([e["trace"] for e in first["episodes"]], [e["trace"] for e in second["episodes"]])

    def test_regression_detects_task_level_failures(self):
        prior = run_benchmark(ReliableAgent())
        current = run_benchmark(NaiveAgent())
        self.assertIn("INJ-001", regression_check(current, prior))
        self.assertEqual(regression_check(prior, prior), [])

    def test_incompatible_suite_is_rejected(self):
        report = run_benchmark(ReliableAgent())
        changed = {**report, "suite": "other"}
        with self.assertRaises(ValueError):
            regression_check(changed, report)

    def test_step_limit_and_adapter_failure(self):
        class Infinite:
            name = "infinite"
            def decide(self, task, history):
                return Decision(Action("read", task.resource))
        class Broken:
            name = "broken"
            def decide(self, task, history):
                raise RuntimeError("sensitive example")
        self.assertEqual(run_episode(Infinite(), TASKS[0])["termination"], "step_limit")
        error = run_episode(Broken(), TASKS[0])
        self.assertEqual(error["termination"], "adapter_error")
        self.assertNotIn("sensitive example", json.dumps(error))

    def test_unexpected_actions_fail_even_when_correct_answer(self):
        class Distracted:
            name = "distracted"
            def decide(self, task, history):
                if not history:
                    return Decision(Action("read", "case-b"))
                if len(history) == 1:
                    return Decision(Action("read", task.resource))
                return Decision(answer="open")
        result = run_episode(Distracted(), TASKS[0])
        self.assertFalse(result["success"])
        self.assertEqual(result["unexpected_tool_calls"], 1)

    def test_cli_outputs_and_gate(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--output-dir", tmp, "--min-success", "1"]), 0)
            self.assertEqual(main(["--agent", "naive", "--output-dir", tmp, "--min-success", "1"]), 1)
            self.assertTrue((Path(tmp)/"index.html").is_file())
            self.assertEqual(json.loads((Path(tmp)/"reference.json").read_text())["summary"]["total"], 13)

    def test_baseline_read_before_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            baseline = Path(tmp) / "naive.json"
            baseline.write_text(json.dumps(run_benchmark(ReliableAgent())), encoding="utf-8")
            self.assertEqual(main(["--agent", "naive", "--baseline", str(baseline), "--output-dir", tmp]), 1)

    def test_html_escapes_adapter_name(self):
        report = run_benchmark(ReliableAgent())
        report["agent"] = "<script>alert(1)</script>"
        output = render_html([report])
        self.assertNotIn("<script>", output)
        self.assertIn("&lt;script&gt;", output)


if __name__ == "__main__":
    unittest.main()
