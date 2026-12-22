# Continuity

Active handover. Replace stale lines instead of appending history (keep under ~35 lines).
Sprint history lives in [docs/sprints/README.md](../sprints/README.md); open decisions in [ROADMAP.md](../sprints/ROADMAP.md).

## Active Work
- **Sprint 1.3 SwedPop** (`VERIFIED`). Branch `sprint/1.3-swedpop-exploration-archival-linkage`, PR open. `[USER]` Do not merge before the publication review.
  - The public docs are sanitised: methodology, schema and synthetic ids only.
  - Measured findings are local: `data/swedpop/report/` (including `findings/`).
- **Sprint 1.2** is merged (PR #3, `046a9f7`). Its test split has been evaluated once per configuration; do not re-evaluate it.
- Local data lives in the ignored `data/` folder:
  - `data/ardis/`: recreatable.
  - `data/raw/rotemansarkivet/`: CC BY scans, Stockholmskällan post 8502.
  - SwedPop: `data/raw/*.csv`, the documentation PDF and `data/raw/swedpop-codelists/`. Restricted: never commit or upload it, and never print records.

## Open Decisions / Blockers
- `[USER-REVIEW]` Publication review of SwedPop aggregates. The SwedPop terms forbid distributing the data or any part of it to third parties.
- `[USER]` 2026-12-22: ARDIS-trained weights stay unpublished until there is explicit permission or clear terms.
