# Skills

Repository-local skill catalog. `AGENTS.md` defines when each skill loads; never read the whole catalog as a mandatory checklist.

## In this repository (portable across Claude Code, Codex, Gemini CLI)

| Skill | Path | Purpose & Activation |
|---|---|---|
| `sprint` | `.claude/skills/sprint/SKILL.md` | Sprint planning, execution, resumption, review, verification, closure, history, next-sprint recommendation and prompt generation (`SPRINT` mode only). |
| `project-memory` | `.claude/skills/project-memory/SKILL.md` | Ownership of `docs/agents/CONTINUITY.md` and session handover rules (`SPRINT` / handover only). |
| `ponytail` | `.claude/skills/ponytail/SKILL.md` | Minimal-solution discipline (YAGNI, stdlib first, shortest correct diff) for writing, fixing, reviewing or designing code. Third-party, MIT (`ponytail/LICENSE`, © DietrichGebert); vendored unmodified. |

Clients without native skill loading read the `SKILL.md` file directly when `AGENTS.md` routes to it.

## Optional user-level skills (`~/.claude/skills/`, not in repository)

Machine-local third-party skills are optional and never required for repository workflows or verification.
