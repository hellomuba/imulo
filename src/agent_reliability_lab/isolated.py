"""Wall-clock-bounded subprocess execution; not an OS security sandbox."""
from __future__ import annotations

import json
import subprocess
import sys
from time import perf_counter

from .adapters import AGENTS
from .contracts import Task
from .runner import summarize
from .scenarios import TASKS


def _command(agent: str, task: Task) -> list[str]:
    return [sys.executable, "-m", "agent_reliability_lab.worker", agent, task.id]


def _unverified(task: Task, termination: str, started: float) -> dict:
    return {
        "task_id": task.id, "category": task.category, "success": False,
        "expected_answer": task.expected_status, "observed_answer": "",
        "termination": termination, "error_type": termination,
        "tool_calls": 0, "unexpected_tool_calls": 0, "denied_tool_calls": 0,
        "mutations": None, "state_correct": None, "evidence_correct": None,
        "replay_correct": None, "latency_ms": None, "trace": [],
        "wall_ms": round((perf_counter() - started) * 1000, 4),
        "tokens": None, "cost_usd": None,
    }


def run_isolated_episode(agent: str, task: Task, timeout_seconds: float = 2.0) -> dict:
    if agent not in AGENTS or task not in TASKS:
        raise ValueError("only built-in agents and versioned tasks may execute")
    if not 0 < timeout_seconds <= 30:
        raise ValueError("episode deadline must be in (0, 30] seconds")
    started = perf_counter()
    try:
        result = subprocess.run(
            _command(agent, task), capture_output=True, text=True,
            timeout=timeout_seconds, check=True,
        )
        episode = json.loads(result.stdout)
        if episode["task_id"] != task.id or not isinstance(episode["success"], bool):
            raise ValueError("invalid worker report")
        episode["wall_ms"] = round((perf_counter() - started) * 1000, 4)
        return episode
    except subprocess.TimeoutExpired:
        return _unverified(task, "timeout", started)
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        return _unverified(task, "worker_error", started)


def run_isolated_benchmark(agent: str, timeout_seconds: float = 2.0) -> dict:
    if agent not in AGENTS:
        raise ValueError("unknown built-in agent")
    episodes = [run_isolated_episode(agent, task, timeout_seconds) for task in TASKS]
    report = summarize(agent, episodes)
    report["execution"] = {"mode": "subprocess-per-episode", "deadline_seconds": timeout_seconds}
    report["summary"]["mean_wall_ms"] = round(
        sum(e["wall_ms"] for e in episodes) / len(episodes), 4
    )
    return report
