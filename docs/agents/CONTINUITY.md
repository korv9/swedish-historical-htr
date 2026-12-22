# Continuity

Active handover. Replace stale lines instead of appending history (keep under ~35 lines).
Sprint history lives in [docs/sprints/README.md](../sprints/README.md); open decisions in [ROADMAP.md](../sprints/ROADMAP.md).

## Active Work
- **Sprint 1.3 SwedPop** (`VERIFIED`). PR #4; publication review passed and merge approved (`[USER]` 2026-12-22).
  - The public docs are sanitised: methodology, schema and synthetic ids only.
  - Measured findings are local: `data/swedpop/report/` (including `findings/`).
- **Sprint 1.2** is merged (PR #3, `046a9f7`). Its test split has been evaluated once per configuration; do not re-evaluate it.
- Local data lives in the ignored `data/` folder:
  - `data/ardis/`: recreatable, except `suspected-label-errors.csv` and `public-redactions.md` (ARDIS ids removed from public files 2026-12-22; keep them local).
  - `data/raw/rotemansarkivet/`: CC BY scans, Stockholmskällan post 8502.
  - SwedPop: `data/raw/*.csv`, the documentation PDF and `data/raw/swedpop-codelists/`. Restricted: never commit or upload it, and never print records.

## Open Decisions / Blockers
- `[USER-REVIEW]` Publication review of SwedPop aggregates. The SwedPop terms forbid distributing the data or any part of it to third parties.
- `[USER]` 2026-12-22: ARDIS-trained weights stay unpublished until there is explicit permission or clear terms.
- `[USER-PENDING]` ARDIS ids remain in Git history and one Actions artifact (ROADMAP). Do not rewrite history without separate approval.
