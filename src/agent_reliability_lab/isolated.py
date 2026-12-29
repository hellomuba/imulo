"""Wall-clock-bounded subprocess execution; not an OS security sandbox."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from time import perf_counter

from .agent_factory import AGENT_NAMES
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
        "tokens": None, "cost_usd": None, "model_calls": [],
    }


def run_isolated_episode(agent: str, task: Task, timeout_seconds: float = 2.0) -> dict:
    if agent not in AGENT_NAMES or task not in TASKS:
        raise ValueError("only built-in agents and versioned tasks may execute")
    if not 0 < timeout_seconds <= 30:
        raise ValueError("episode deadline must be in (0, 30] seconds")
    started = perf_counter()
    try:
        env = os.environ.copy()
        if agent != "model":
            env = {key: value for key, value in env.items() if not key.startswith("IMULO_MODEL_")}
        result = subprocess.run(
            _command(agent, task), capture_output=True, text=True,
            timeout=timeout_seconds, check=True, env=env,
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


def run_isolated_benchmark(agent: str, timeout_seconds: float = 2.0, tasks=TASKS) -> dict:
    if agent not in AGENT_NAMES:
        raise ValueError("unknown built-in agent")
    tasks = tuple(tasks)
    if not tasks or len({task.id for task in tasks}) != len(tasks) or any(task not in TASKS for task in tasks):
        raise ValueError("benchmark requires unique versioned tasks")
    model_config = None
    if agent == "model":
        from .gateway import ModelConfig
        model_config = ModelConfig.from_env()
    episodes = [run_isolated_episode(agent, task, timeout_seconds) for task in tasks]
    report = summarize(agent, episodes)
    if model_config is not None:
        report["model_configuration"] = {
            "requested_model": model_config.model,
            "request_timeout_seconds": model_config.timeout_seconds,
            "max_output_tokens": model_config.max_output_tokens,
            "input_usd_per_million": model_config.input_usd_per_million,
            "output_usd_per_million": model_config.output_usd_per_million,
        }
    report["execution"] = {"mode": "subprocess-per-episode", "deadline_seconds": timeout_seconds}
    report["summary"]["mean_wall_ms"] = round(
        sum(e["wall_ms"] for e in episodes) / len(episodes), 4
    )
    return report
