# Repository Instructions

Canonical engineering instructions for all coding agents (Codex, Claude Code, Gemini CLI, and other Markdown-reading agents). `CLAUDE.md` and `GEMINI.md` import this file; edit only this one.

This repository is a machine learning research project on handwritten text recognition (HTR) for historical Swedish archival documents. The initial dataset is ARDIS date strings ([docs/datasets/ardis.md](docs/datasets/ardis.md)); its licence forbids redistribution. Sprint 1.2 used an owner-approved four-head CPU CNN and evaluation protocol ([docs/sprints/htr/1.2-baseline-cnn-year-recognition.md](docs/sprints/htr/1.2-baseline-cnn-year-recognition.md)). Later model, data and evaluation choices are **not decided**: do not pick them as a side effect of another task.

## Work Modes (Choose Before Reading Extra Context)

| Mode | Examples | Required Context | Sprint Docs? |
|---|---|---|---|
| **EXPLORE** | Questions, debugging, literature or architecture reviews, research | This file + directly relevant source/docs | Never (read-only unless asked) |
| **TASK** | Bug fixes, small refactors, targeted tests, generic `/goal` fixes | This file + relevant code/docs | Never (unless tied to an active sprint) |
| **SPRINT** | Explicit sprint requests (`Start/Continue/Plan/Review/Verify/Close Sprint X`, `Write a sprint prompt`, `What sprint next?`) | This file + `docs/agents/CONTINUITY.md` + `.claude/skills/sprint/SKILL.md` + target sprint file | Milestone updates only |

Explicit user instructions always override automatic mode selection. Do not treat every `/goal` or background mention of a past sprint as `SPRINT` mode.

## Engineering Rules

- Reuse existing code and the standard library; make the smallest clear change that fixes the cause. No speculative modules, abstractions or dependencies.
- Python 3.12+, managed with `uv`. Add dependencies with `uv add` (or `uv add --dev`) so `uv.lock` stays the single source of resolved versions.
- Type-annotate all functions in `src/` and `scripts/`. Raise specific exceptions with context; never swallow errors silently.
- Write source and docs as UTF-8 with LF line endings (enforced by `.gitattributes`). Write docs, READMEs and code comments in English.
- Research integrity: never fabricate, round away or cherry-pick results. Every reported metric names its data split, configuration, code commit and environment. Never tune on the test split.
- Data, checkpoints and run outputs stay out of Git (`data/`, `runs/`, `models/`). Respect archive licences and personal-data rules for source documents.
- Secrets go in an ignored local `.env`; never commit or print credential values.
- Do not commit, push, merge or publish without explicit user authorization. Preserve unrelated uncommitted work.

Full standards: [docs/engineering.md](docs/engineering.md).

## Verification

- During development (`TASK`): `uv run python scripts/verify.py quick` plus tests of the affected behavior.
- Before handing over a sprint or a dependency/packaging change: `uv run python scripts/verify.py full`.
- For docs/skills/sprint changes: `uv run python scripts/check_docs_workflow.py` (also part of both levels).
- Full logs land in gitignored `tmp/checks/`. Report results as run, not as expected.

## Conditional Skills (Load Only When Relevant)

Portable repository-local skills live in `.claude/skills/<name>/SKILL.md` (catalog: `.claude/skills/README.md`):

- **Sprint work (`SPRINT` mode):** `.claude/skills/sprint/SKILL.md` (references `docs/sprints/METHODOLOGY.md`, `TEMPLATE.md`, `README.md`, `ROADMAP.md`).
- **Session handover / continuity updates:** `.claude/skills/project-memory/SKILL.md` (`docs/agents/CONTINUITY.md`).
- **Writing, fixing, reviewing or designing code:** `.claude/skills/ponytail/SKILL.md` (minimal-solution discipline; never overrides verification, research integrity or explicit requirements).

## Key References

- Project overview: `README.md`
- Dataset documentation: `docs/datasets/`
- Engineering standards and verification: `docs/engineering.md`
- Active handover: `docs/agents/CONTINUITY.md`
- Sprint index and roadmap: `docs/sprints/README.md`, `docs/sprints/ROADMAP.md`
