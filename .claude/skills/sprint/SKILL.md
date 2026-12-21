---
name: sprint
description: Engineering and research sprint workflow for planning, executing, resuming, reviewing, verifying, closing and recommending sprints in this HTR repository. Activate ONLY for explicit sprint requests (e.g. "start/continue/plan/review/verify/close Sprint X", "write a sprint prompt", "what sprint next"). Never activate for ordinary bug fixes, small refactors, read-only questions, or generic /goal tasks outside sprint work.
---

# Sprint Management Skill

Manage structured engineering and research sprints without adding bureaucracy to ordinary tasks.

Authoritative references (do not duplicate them here):
- Process, lifecycle, evidence and experiment standards: `docs/sprints/METHODOLOGY.md`
- Sprint record template: `docs/sprints/TEMPLATE.md`
- Chronological index: `docs/sprints/README.md`
- Proposed priorities and open decisions: `docs/sprints/ROADMAP.md`

## Activation & Non-Activation Rules

**Activate ONLY when the user explicitly requests sprint work**, such as:
- Starting, continuing, reviewing, verifying or closing a numbered sprint (`"Start Sprint 1.1"`, `"Continue the current sprint"`, `"Close Sprint 1.0"`).
- Planning a sprint, recommending the next sprint, viewing sprint history, or generating a sprint prompt (`"Plan the dataset sprint"`, `"Write a goal prompt for Sprint 1.1"`, `"What should we do next?"`).
- Invoking `/sprint <operation>` (where supported by the client) or equivalent natural language in English or Swedish.

**Do NOT activate when:**
- The request is a minor bug fix, single-file refactor, or small feature (`TASK` mode).
- The request is a read-only question or investigation (`EXPLORE` mode, e.g. `"How does CTC loss handle blanks?"`).
- The user uses `/goal` for an ordinary task (`"/goal Speed up this data loader"`).
- The user mentions an earlier sprint only as background context, or explicitly says `"Outside the current sprint, ..."`.

Explicit user instructions always take precedence over automatic mode selection.

## Supported Operations

Use natural language (English or Swedish) in any client, or `/sprint <op>` where the client supports skill commands:

| Operation | Behavior | Side Effects Allowed |
|---|---|---|
| `plan` | Investigate code, data and prior results, establish a baseline, apply the 4 pre-planning questions in `METHODOLOGY.md`, output a concise sprint plan. | **Read-only** (no code edits, no sprint start). |
| `start` | Identify `<project>` and `<id>`, create `docs/sprints/<project>/<id>-<slug>.md` from `TEMPLATE.md`, register it in `docs/sprints/README.md`, record starting commit & baseline, execute authorized scope, update the doc at meaningful milestones only. | Authorized implementation + sprint doc + index registration. |
| `continue` | Read `docs/agents/CONTINUITY.md`, the active sprint doc and `git status`/`git diff`; reconcile completed vs remaining work; resume without restarting or discarding uncommitted edits. | Authorized continuation + milestone updates. |
| `status` | Report sprint, objective, completed vs remaining acceptance criteria, blockers, branch/commit and next action. | **Read-only** (never edit files to display status). |
| `review` | Independent engineering and research review (correctness, reproducibility, data leakage, evaluation validity, tests, acceptance criteria) with file + line evidence. | **Read-only** (do not auto-fix unless asked). |
| `verify` | Run `scripts/verify.py quick`/`full`, docs checks, and any experiment reproduction the sprint requires; label outcomes `locally verified`, `CI verified`, `merged`, `reproduced`, `blocked`, `unverified`. | Verification runs only. |
| `close` | Reconcile acceptance criteria, record verified outcomes and unresolved limitations, update `docs/sprints/README.md` and `docs/agents/CONTINUITY.md`. Never auto-merge or publish. | Sprint doc, index, continuity updates. |
| `history` | Summarize past sprints from `docs/sprints/README.md` (filter by status/area); open individual files only when needed. | **Read-only**. |
| `next` | Evaluate current code, `ROADMAP.md`, experiment evidence and known limitations; return ranked recommendations with effort/value/risk. Surface open owner decisions instead of making them. | **Read-only** (do not start implementation). |
| `prompt` | Generate a self-contained engineering prompt (English unless requested otherwise) ready for a fresh agent session. | **Read-only** (output prompt text only). |

## Context Loading Strategy (Progressive Disclosure)

1. Load `AGENTS.md` (already in context) + `docs/agents/CONTINUITY.md`.
2. Read `docs/sprints/README.md` to locate the target sprint file.
3. Load only the active sprint file and directly relevant code/docs.
4. Load `docs/sprints/METHODOLOGY.md` or `TEMPLATE.md` only when planning, starting or closing a sprint.
5. Never load every historical sprint file into context.

## Evidence, Milestones & Delivery Boundaries

- **Milestone-only updates:** Update the sprint doc at sprint init, baseline, major decision, key implementation or result milestone, verification, handover and closure. Never edit it after every small command.
- **No fabricated data:** Label every metric with data split, population, timestamp, environment, configuration and commit. Mark retrospective facts with `VERIFIED`, `PARTIALLY_VERIFIED`, `RECONSTRUCTED` or `UNKNOWN`.
- **Open decisions stay open:** Do not choose a dataset, model family or evaluation protocol unless the sprint's authorized scope says the owner has decided it.
- **Delivery boundaries:** Respect the commit/push/merge authorization rules in `AGENTS.md`. Never weaken verification gates.
