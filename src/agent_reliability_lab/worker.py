"""Private worker entry point for trusted built-in adapters."""
from __future__ import annotations

import argparse
import json

from .adapters import AGENTS
from .runner import run_episode
from .scenarios import TASKS


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("agent", choices=AGENTS)
    parser.add_argument("task", choices=[task.id for task in TASKS])
    args = parser.parse_args()
    task = next(task for task in TASKS if task.id == args.task)
    print(json.dumps(run_episode(AGENTS[args.agent](), task), allow_nan=False))


if __name__ == "__main__":
    main()
