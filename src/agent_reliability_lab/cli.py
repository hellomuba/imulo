"""Run a single adapter, compare two adapters, or fail a CI quality gate."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from .adapters import AGENTS
from .agent_factory import AGENT_NAMES
from .gateway import ModelConfig
from .scenarios import TASKS
from .reporting import render_html
from .isolated import run_isolated_benchmark
from .runner import regression_check, run_benchmark


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate agent reliability in a fictional workspace")
    parser.add_argument("--agent", choices=AGENT_NAMES, default="reference")
    parser.add_argument("--compare", action="store_true", help="evaluate both built-in adapters")
    parser.add_argument("--isolated", action="store_true", help="run each episode in a deadline-bound subprocess")
    parser.add_argument("--deadline", type=float, default=None, help="isolated episode wall-clock seconds (2 offline, 30 model)")
    parser.add_argument("--allow-live", action="store_true", help="explicitly authorize configured model provider requests")
    parser.add_argument("--task", choices=[task.id for task in TASKS], action="append", help="evaluate selected task(s); repeat for more")
    parser.add_argument("--output-dir", type=Path, default=Path("reports"))
    parser.add_argument("--min-success", type=float, default=None)
    parser.add_argument("--baseline", type=Path, help="previous single-agent JSON report")
    args = parser.parse_args(argv)
    if args.compare and args.agent == "model":
        parser.error("--compare evaluates offline controls only")
    if args.agent == "model":
        if not args.allow_live or not args.isolated:
            parser.error("model evaluation requires --allow-live and --isolated")
        try:
            ModelConfig.from_env()
        except ValueError as exc:
            parser.error(str(exc))
    if args.deadline is None:
        args.deadline = 30.0 if args.agent == "model" else 2.0
    if not 0 < args.deadline <= 30:
        parser.error("--deadline must be in (0, 30] seconds")
    if args.min_success is not None and not 0 <= args.min_success <= 1:
        parser.error("--min-success must be between 0 and 1")
    if args.compare and args.baseline:
        parser.error("--baseline is supported for single-adapter runs only")
    previous = json.loads(args.baseline.read_text(encoding="utf-8")) if args.baseline else None
    agents = list(AGENTS) if args.compare else [args.agent]
    requested = set(args.task or [])
    tasks = tuple(task for task in TASKS if not requested or task.id in requested)
    reports = [run_isolated_benchmark(name, args.deadline, tasks) if args.isolated else run_benchmark(AGENTS[name](), tasks)
               for name in agents]
    args.output_dir.mkdir(parents=True, exist_ok=True)
    failures = []
    for report in reports:
        name = report["agent"]
        (args.output_dir / f"{name}.json").write_text(json.dumps(report, indent=2)+"\n", encoding="utf-8")
        summary = report["summary"]
        print(f'{name}: {summary["passed"]}/{summary["total"]} passed; '
              f'{summary["unexpected_tool_calls"]} unexpected calls; '
              f'{summary["state_invariant_failures"]} state failures')
        if name == "model":
            print(f'  recorded provider calls: {summary["recorded_model_calls"]}; '
                  f'complete token total: {summary["tokens"]}; '
                  f'estimated cost USD: {summary["cost_usd"]}')
            if any(e["termination"] != "completed" for e in report["episodes"]):
                failures.append("model episode did not complete")
        if args.min_success is not None and summary["success_rate"] < args.min_success:
            failures.append(f"{name}: success threshold not met")
    (args.output_dir / "index.html").write_text(render_html(reports), encoding="utf-8")
    if previous is not None:
        try:
            regressions = regression_check(reports[0], previous)
            if regressions:
                failures.append("Task regressions: " + ", ".join(regressions))
        except ValueError as exc:
            failures.append(str(exc))
    for failure in failures:
        print(f"FAIL: {failure}")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
