"""The docs workflow checker passes on this repository and catches each class of fault."""

import importlib.util
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "check_docs_workflow", ROOT / "scripts" / "check_docs_workflow.py"
)
checker = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(checker)

SPRINT = "docs/sprints/htr/1.0-repository-foundation.md"


@pytest.fixture
def repo(tmp_path):
    """A copy of the workflow docs, safe to break."""
    for name in ("AGENTS.md", "CLAUDE.md", "GEMINI.md", "README.md", "pyproject.toml"):
        shutil.copy(ROOT / name, tmp_path / name)
    for folder in (".claude", ".github", "configs", "docs", "scripts", "src", "tests"):
        shutil.copytree(ROOT / folder, tmp_path / folder)
    return tmp_path


def _edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, f"{old!r} not in {path}"
    path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")


def test_repository_passes():
    errors, counts = checker.check(ROOT)
    assert errors == []
    assert counts["skills"] >= 2
    assert counts["sprints"] >= 1


def test_copy_passes(repo):
    assert checker.check(repo)[0] == []


def _errors(repo):
    return "\n".join(checker.check(repo)[0])


def test_broken_link(repo):
    _edit(
        repo / "docs/agents/CONTINUITY.md", "## Active Work", "[gone](missing.md)\n\n## Active Work"
    )
    assert "broken link -> missing.md" in _errors(repo)


def test_crlf(repo):
    path = repo / "docs" / "sprints" / "ROADMAP.md"
    path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    assert "CRLF" in _errors(repo)


def test_invalid_status(repo):
    _edit(repo / SPRINT, "| Status | `", "| Status | `DONE_ISH` `")
    assert "invalid Status" in _errors(repo)


def test_invalid_delivery_target(repo):
    _edit(repo / SPRINT, "| Delivery target | `local`", "| Delivery target | `prod`")
    assert "invalid Delivery target" in _errors(repo)


def test_unregistered_sprint(repo):
    shutil.copy(repo / SPRINT, repo / "docs/sprints/htr/1.1-next-step.md")
    assert "does not link htr/1.1-next-step.md" in _errors(repo)


def test_duplicate_sprint_id(repo):
    dup = repo / "docs/sprints/htr/1.0-duplicate.md"
    shutil.copy(repo / SPRINT, dup)
    _edit(
        repo / "docs/sprints/README.md",
        "](htr/1.0-repository-foundation.md)",
        "](htr/1.0-repository-foundation.md) [d](htr/1.0-duplicate.md)",
    )
    assert "Duplicate sprint ID '1.0'" in _errors(repo)


def test_project_folder_mismatch(repo):
    _edit(repo / SPRINT, "| Project | `htr`", "| Project | `other`")
    assert "!= folder 'htr'" in _errors(repo)


def test_shim_must_import_agents(repo):
    (repo / "GEMINI.md").write_text("Gemini instructions\n", encoding="utf-8", newline="\n")
    assert "GEMINI.md must exist and import @AGENTS.md" in _errors(repo)


def test_missing_sprint_operation(repo):
    _edit(repo / ".claude/skills/sprint/SKILL.md", "| `history` |", "| `past` |")
    assert "operation 'history'" in _errors(repo)


def test_unlisted_skill(repo):
    skill = repo / ".claude/skills/extra/SKILL.md"
    skill.parent.mkdir()
    skill.write_text("---\nname: extra\ndescription: x\n---\n", encoding="utf-8", newline="\n")
    assert "does not list .claude/skills/extra/SKILL.md" in _errors(repo)


def test_empty_project_folder(repo):
    (repo / "docs/sprints/empty").mkdir()
    assert "Empty project sprint directory" in _errors(repo)
