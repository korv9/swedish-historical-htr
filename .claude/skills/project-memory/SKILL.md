---
name: project-memory
description: Governs ownership of docs/agents/CONTINUITY.md and session handovers. Use for SPRINT handovers, resuming interrupted work, or recording owner decisions that affect active work. Do not load for minor read-only questions or one-file bug fixes.
---

# Project Memory & Continuity

Facts live in one place; other files link to it.

| File | Owner | Holds | Changed by |
|---|---|---|---|
| `docs/agents/CONTINUITY.md` | Agent | Active handover (`Active Work`, `Open Decisions / Blockers`) under ~35 lines | Agent at handover; replace stale lines, never append history |
| `docs/sprints/README.md` | Agent | Sprint history | Agent at sprint start and close |
| `docs/sprints/ROADMAP.md` | Owner | Proposed and approved direction | Agent may add `PROPOSED` items; only the owner marks an item `APPROVED` |
| `README.md` | Owner | Project purpose and current state | Agent when the described state changes, in the same change |

## Session Start (SPRINT / Handover Only)

1. Read `docs/agents/CONTINUITY.md`.
2. Verify the active branch, commit and uncommitted files (`git status`) before building on them.
3. If a doc disagrees with the code, note the difference in your reply; fix the doc only if it is agent-owned.

## Handover Format

Before stopping substantial or interrupted work, update the relevant bullet(s) in `docs/agents/CONTINUITY.md`:
- Include: active sprint (if any), branch + base commit, what is implemented/uncommitted, verification state, blockers, next concrete action, and a link to the authoritative sprint doc.
- Tag lines with provenance: `[CODE]`, `[TOOL]`, `[EXPERIMENT]`, `[DOCS]`, `[USER]`, `[USER-PENDING]`, `[USER-REVIEW]`.
- Record owner decisions as `[USER]` with the date; record decisions awaiting the owner as `[USER-PENDING]`.
- Delete finished items once merged and verified; never append transcripts, prompts, secrets or personal data from source documents.
