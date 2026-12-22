"""The verification runner exposes the documented levels and rejects unknown ones."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _run(*args):
    return subprocess.run(
        [sys.executable, "scripts/verify.py", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_quick_plan_lists_steps():
    result = _run("quick", "--plan")
    assert result.returncode == 0
    steps = [line.split(":", 1)[0] for line in result.stdout.splitlines()]
    assert steps == ["ruff-check", "ruff-format", "docs-workflow", "pytest-fast"]


def test_unknown_level_is_rejected():
    assert _run("everything").returncode == 2
