"""Deterministic validator for agent instructions, skills, sprint records and continuity docs.

Standard library only, no network access.
Usage: python scripts/check_docs_workflow.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

VALID_STATUSES = {
    "PLANNED",
    "INVESTIGATING",
    "IN_PROGRESS",
    "IMPLEMENTED",
    "VERIFIED",
    "DEPLOYED",
    "PRODUCTION_VERIFIED",
    "BLOCKED",
    "SUPERSEDED",
}
VALID_CONFIDENCE = {"VERIFIED", "PARTIALLY_VERIFIED", "RECONSTRUCTED", "UNKNOWN"}
VALID_DELIVERY = {"local", "pr_merged", "production_verified"}
REQUIRED_SPRINT_DOCS = ("README.md", "METHODOLOGY.md", "TEMPLATE.md", "ROADMAP.md")
SPRINT_OPERATIONS = (
    "plan",
    "start",
    "continue",
    "status",
    "review",
    "verify",
    "close",
    "history",
    "next",
    "prompt",
)
WORK_MODES = ("EXPLORE", "TASK", "SPRINT")

LINK_RE = re.compile(r"\[[^\]]+\]\(([^)#\s]+)(?:#[^)]*)?\)")
FIELD_RE = re.compile(
    r"^\|\s*(Project|Status|Delivery target|Confidence)\s*\|\s*`?([^`|]+?)`?\s*\|", re.M
)
SPRINT_NAME_RE = re.compile(r"^\d+(\.\d+)+-[a-z0-9]+(-[a-z0-9]+)*\.md$")


def _rel(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def _check_file(path: Path, root: Path, errors: list[str]) -> str:
    """Check LF endings and relative links; return the decoded text."""
    raw = path.read_bytes()
    if b"\r\n" in raw:
        errors.append(f"{_rel(path, root)}: CRLF line endings (expected LF)")
    text = raw.decode("utf-8")
    for target in LINK_RE.findall(text):
        if target.startswith(("http://", "https://", "mailto:")):
            continue
        if not (path.parent / target).resolve().exists():
            errors.append(f"{_rel(path, root)}: broken link -> {target}")
    return text


def check(root: Path) -> tuple[list[str], dict[str, int]]:
    """Return (errors, counts) for the workflow docs under ``root``."""
    errors: list[str] = []

    # 1. Canonical instructions and agent shims.
    agents_md = root / "AGENTS.md"
    if not agents_md.is_file():
        errors.append("Missing canonical root AGENTS.md")
    else:
        text = _check_file(agents_md, root, errors)
        if "@CLAUDE.md" in text or "@GEMINI.md" in text:
            errors.append("AGENTS.md must not @import CLAUDE.md or GEMINI.md")
        for mode in WORK_MODES:
            if f"**{mode}**" not in text:
                errors.append(f"AGENTS.md does not define work mode {mode}")
    for shim_name in ("CLAUDE.md", "GEMINI.md"):
        shim = root / shim_name
        if not shim.is_file() or "@AGENTS.md" not in _check_file(shim, root, errors):
            errors.append(f"{shim_name} must exist and import @AGENTS.md")

    # 2. Repository-local skills: frontmatter, catalog registration.
    skills_dir = root / ".claude" / "skills"
    catalog = skills_dir / "README.md"
    catalog_text = _check_file(catalog, root, errors) if catalog.is_file() else ""
    if not catalog_text:
        errors.append("Missing skill catalog .claude/skills/README.md")
    skill_files = sorted(skills_dir.glob("*/SKILL.md"))
    if not skill_files:
        errors.append("No SKILL.md files found under .claude/skills/")
    for sf in skill_files:
        text = _check_file(sf, root, errors)
        if not text.startswith("---\n"):
            errors.append(f"{_rel(sf, root)}: missing YAML frontmatter")
            continue
        fm = text.split("---\n", 2)[1]
        name = re.search(r"^name:\s*(\S+)", fm, re.M)
        if not name or not re.search(r"^description:\s*\S+", fm, re.M):
            errors.append(f"{_rel(sf, root)}: frontmatter missing name or description")
        elif name.group(1) != sf.parent.name:
            errors.append(f"{_rel(sf, root)}: name '{name.group(1)}' != folder '{sf.parent.name}'")
        if f"`{_rel(sf, root)}`" not in catalog_text:
            errors.append(f".claude/skills/README.md does not list {_rel(sf, root)}")
    sprint_skill = skills_dir / "sprint" / "SKILL.md"
    if sprint_skill.is_file():
        text = sprint_skill.read_text(encoding="utf-8")
        for op in SPRINT_OPERATIONS:
            if f"| `{op}` |" not in text:
                errors.append(f"sprint skill does not define operation '{op}'")
    else:
        errors.append("Missing .claude/skills/sprint/SKILL.md")
    if not (skills_dir / "project-memory" / "SKILL.md").is_file():
        errors.append("Missing .claude/skills/project-memory/SKILL.md")

    # 3. Sprint docs, index registration, metadata, unique IDs per project.
    sprints_root = root / "docs" / "sprints"
    for req in REQUIRED_SPRINT_DOCS:
        if not (sprints_root / req).is_file():
            errors.append(f"Missing required sprint doc: docs/sprints/{req}")
    index = sprints_root / "README.md"
    index_text = index.read_text(encoding="utf-8") if index.is_file() else ""
    sprint_count = 0
    project_dirs = (
        sorted(p for p in sprints_root.iterdir() if p.is_dir()) if sprints_root.is_dir() else []
    )
    for proj_dir in project_dirs:
        proj = proj_dir.name
        sprint_files = sorted(proj_dir.glob("*.md"))
        if not sprint_files:
            errors.append(f"Empty project sprint directory: {_rel(proj_dir, root)}")
        seen: set[str] = set()
        for sf in sprint_files:
            sprint_count += 1
            rel = _rel(sf, root)
            if not SPRINT_NAME_RE.match(sf.name):
                errors.append(f"{rel}: file name must be '<id>-<slug>.md'")
            index_link = sf.relative_to(sprints_root).as_posix()
            if f"({index_link})" not in index_text:
                errors.append(f"docs/sprints/README.md does not link {index_link}")
            sprint_id = sf.stem.split("-", 1)[0]
            if sprint_id in seen:
                errors.append(f"Duplicate sprint ID '{sprint_id}' in project '{proj}'")
            seen.add(sprint_id)
            fields = dict(FIELD_RE.findall(sf.read_text(encoding="utf-8")))
            if fields.get("Project") != proj:
                errors.append(f"{rel}: Project '{fields.get('Project')}' != folder '{proj}'")
            if fields.get("Status") not in VALID_STATUSES:
                errors.append(f"{rel}: invalid Status '{fields.get('Status')}'")
            if fields.get("Delivery target") not in VALID_DELIVERY:
                errors.append(f"{rel}: invalid Delivery target '{fields.get('Delivery target')}'")
            if fields.get("Confidence") not in VALID_CONFIDENCE:
                errors.append(f"{rel}: invalid Confidence '{fields.get('Confidence')}'")

    # 4. Line endings and links across all workflow docs.
    continuity = root / "docs" / "agents" / "CONTINUITY.md"
    if not continuity.is_file():
        errors.append("Missing docs/agents/CONTINUITY.md")
    doc_files = [
        root / "README.md",
        continuity,
        *sorted((root / "docs").rglob("*.md")),
    ]
    for df in dict.fromkeys(doc_files):
        if df.is_file() and df != agents_md:
            _check_file(df, root, errors)

    return errors, {"skills": len(skill_files), "sprints": sprint_count}


def main() -> int:
    errors, counts = check(ROOT)
    if errors:
        print("check_docs_workflow: FAIL")
        for err in dict.fromkeys(errors):
            print(f"  - {err}")
        return 1
    print(
        f"check_docs_workflow: PASS ({counts['skills']} skills, {counts['sprints']} sprint records)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
