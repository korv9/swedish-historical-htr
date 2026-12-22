"""Repository verification runner.

Usage:
    uv run python scripts/verify.py quick   # lint, format, docs workflow, fast tests
    uv run python scripts/verify.py full    # quick + lockfile, all tests, package build
    uv run python scripts/verify.py full --plan   # print the steps without running them

Steps stop at the first failure. Full output of each step is saved under tmp/checks/.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOG_DIR = ROOT / "tmp" / "checks"


def _uv() -> str:
    # `uv run` exports the path of its own binary as UV.
    uv = os.environ.get("UV") or shutil.which("uv")
    if not uv:
        sys.exit("uv not found: run through `uv run python scripts/verify.py ...`")
    return uv


def plan(level: str) -> list[tuple[str, list[str]]]:
    py = sys.executable
    lint = [
        ("ruff-check", [py, "-m", "ruff", "check", "."]),
        ("ruff-format", [py, "-m", "ruff", "format", "--check", "."]),
        ("docs-workflow", [py, "scripts/check_docs_workflow.py"]),
    ]
    if level == "quick":
        return [*lint, ("pytest-fast", [py, "-m", "pytest", "-q", "-m", "not slow"])]
    uv = _uv()
    return [
        ("uv-lock", [uv, "lock", "--check"]),
        *lint,
        ("pytest-all", [py, "-m", "pytest", "-q"]),
        ("build", [uv, "build", "--out-dir", str(LOG_DIR / "dist")]),
    ]


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in ("quick", "full"):
        print("Usage: uv run python scripts/verify.py {quick|full} [--plan]", file=sys.stderr)
        return 2
    steps = plan(argv[0])
    if "--plan" in argv:
        for name, cmd in steps:
            print(f"{name}: {' '.join(cmd)}")
        return 0

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    for name, cmd in steps:
        t0 = time.monotonic()
        result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)
        log = LOG_DIR / f"{name}.log"
        log.write_text(result.stdout + result.stderr, encoding="utf-8")
        status = "ok" if result.returncode == 0 else "FAIL"
        print(f"[{status}] {name} ({time.monotonic() - t0:.1f}s)")
        if result.returncode != 0:
            excerpt = (result.stdout + result.stderr).strip().splitlines()[-20:]
            print("\n".join(f"    {line}" for line in excerpt))
            print(f"Full log: {log.relative_to(ROOT).as_posix()}")
            return result.returncode
    print(f"verify {argv[0]}: PASS ({time.monotonic() - started:.1f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
