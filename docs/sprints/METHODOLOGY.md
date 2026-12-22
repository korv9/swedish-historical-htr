# Engineering & Research Sprint Methodology

Authoritative reference for structured sprints in this repository. Loaded on demand by `.claude/skills/sprint/SKILL.md` when planning, starting or closing a sprint.

## 1. Work Modes

| Mode | When to use | Mandatory context | Sprint docs touched? |
|---|---|---|---|
| **EXPLORE** | Questions, debugging, literature or architecture reviews, research | `AGENTS.md` + directly relevant files | Never |
| **TASK** | Bug fixes, small refactors, targeted tests | `AGENTS.md` + relevant code/docs | Never (unless explicitly tied to an active sprint) |
| **SPRINT** | Multi-step initiatives explicitly requested as a sprint | `AGENTS.md` + `CONTINUITY.md` + active sprint doc | Yes, at milestones only |

## 2. Pre-Planning Deep-Thinking Check

Before finalizing a sprint plan, answer four questions (to deepen rigor without inflating scope):
1. **Professional breadth:** What would an experienced ML engineer or researcher investigate beyond the literal prompt (prior work, data licences, leakage risks, evaluation validity)?
2. **Primary evidence:** Which code paths, data samples, logs, run directories or published baselines must be inspected directly?
3. **Concrete methods:** Which existing repository tools, scripts and tests should be reused?
4. **Independent verification:** What independent check proves the result is correct (a held-out split, a rerun from a clean checkout, a hand-checked sample), not just reusing the implementation under test?

## 3. Baseline Measurements

Record a baseline before changing behavior. For engineering sprints this is the current state of code, tests and tooling. For research sprints it is the reference result the sprint is trying to beat, measured under the same split and metric (for HTR typically character error rate and word error rate). A baseline that cannot be measured yet is recorded as `UNKNOWN`, not estimated.

## 4. Lifecycle States

Each sprint records both an **Execution status** and an agreed **Delivery target** (`local`, `pr_merged`, `production_verified`) so local tooling or research sprints are never falsely marked incomplete:

- `PLANNED`: scoped and documented; no implementation started.
- `INVESTIGATING`: read-only baseline and root-cause analysis in progress.
- `IN_PROGRESS`: active implementation on a working branch.
- `IMPLEMENTED`: code/docs complete locally; final verification pending.
- `VERIFIED`: all required local checks pass (`scripts/verify.py quick` / `full`), and required experiments reproduce.
- `DEPLOYED`: merged to `main`; post-merge check pending. Reserved for sprints that ship a released artifact (package, model card, demo).
- `PRODUCTION_VERIFIED`: a released artifact is independently verified. Reserved like `DEPLOYED`.
- `BLOCKED`: waiting on an explicit external dependency or owner decision.
- `SUPERSEDED`: replaced by a newer sprint or direction.

## 5. Evidence & Confidence Standards

- **Separate environments:** Never mix local, CI and remote-GPU numbers in the same column without explicit labels.
- **Metric provenance:** Important metrics record value, unit, data split, population/filter, timestamp, source and environment.
- **Historical confidence labels:** `VERIFIED` (direct primary Git/artifact evidence), `PARTIALLY_VERIFIED` (changes verified, metadata inferred), `RECONSTRUCTED` (synthesized from indirect records), `UNKNOWN` (absent; never invent).

## 6. Experiment Records

Every reported experimental result must be traceable to:

| Item | Requirement |
|---|---|
| Code | Git commit SHA; results from a dirty working tree are labelled `exploratory` |
| Configuration | The exact config file or full parameter set, stored with the run |
| Data | Dataset name, version or content hash, and split definition |
| Environment | `uv.lock` (via commit), Python version, hardware, relevant library and driver versions |
| Randomness | Seeds; number of repeated runs and spread when claiming a difference |
| Output | Run directory under `runs/` (gitignored) or an external store, referenced from the sprint doc |

A result is `exploratory` until it has been rerun from a clean checkout of the recorded commit and matches within stated tolerance; it is then `reproduced`. Hyperparameter and model selection use the validation split only; the test split is evaluated once per reported configuration. Negative and null results are recorded too.

## 7. Technical Decisions

Record decisions in the sprint doc's `Investigation & Technical Decisions` section with the alternatives considered and the reason. A decision that outlives the sprint (dataset choice, evaluation protocol, model family) gets an ADR in `docs/adr/` when the first such decision is made; do not create the folder before then.

## 8. Project Organization

- Sprints live under `docs/sprints/<project>/<id>-<slug>.md`. The project folder is `htr`; numbering is `<major>.<minor>` (e.g. `1.0`, `1.1`).
- Do not create empty folders or placeholder files before they have real content.
- Every sprint file is registered in `docs/sprints/README.md`.

## 9. Milestone Updates, Handover & Delivery Boundaries

- Update the active sprint doc only at meaningful milestones (start, baseline, major decision, result, verification, handover, close).
- Hand over through `docs/agents/CONTINUITY.md` (see `.claude/skills/project-memory/SKILL.md`).
- Do not duplicate current architecture inside sprint files; update the authoritative doc and link to it.
- Never commit, push, merge or publish without explicit authorization.
