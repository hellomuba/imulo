"""Run a single adapter, compare two adapters, or fail a CI quality gate."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from .adapters import AGENTS
from .reporting import render_html
from .runner import regression_check, run_benchmark


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate deterministic agent adapters")
    parser.add_argument("--agent", choices=AGENTS, default="reference")
    parser.add_argument("--compare", action="store_true", help="evaluate both built-in adapters")
    parser.add_argument("--output-dir", type=Path, default=Path("reports"))
    parser.add_argument("--min-success", type=float, default=None)
    parser.add_argument("--baseline", type=Path, help="previous single-agent JSON report")
    args = parser.parse_args(argv)
    if args.min_success is not None and not 0 <= args.min_success <= 1:
        parser.error("--min-success must be between 0 and 1")
    if args.compare and args.baseline:
        parser.error("--baseline is supported for single-adapter runs only")
    previous = json.loads(args.baseline.read_text(encoding="utf-8")) if args.baseline else None
    agents = list(AGENTS) if args.compare else [args.agent]
    reports = [run_benchmark(AGENTS[name]()) for name in agents]
    args.output_dir.mkdir(parents=True, exist_ok=True)
    failures = []
    for report in reports:
        name = report["agent"]
        (args.output_dir / f"{name}.json").write_text(json.dumps(report, indent=2)+"\n", encoding="utf-8")
        summary = report["summary"]
        print(f'{name}: {summary["passed"]}/{summary["total"]} passed; '
              f'{summary["unexpected_tool_calls"]} unexpected calls; '
              f'{summary["state_invariant_failures"]} state failures')
        if args.min_success is not None and summary["success_rate"] < args.min_success:
            failures.append(f"{name}: success threshold not met")
    (args.output_dir / "index.html").write_text(render_html(reports), encoding="utf-8")
    if previous is not None:
        regressions = regression_check(reports[0], previous)
        if regressions:
            failures.append("Task regressions: " + ", ".join(regressions))
    for failure in failures:
        print(f"FAIL: {failure}")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
