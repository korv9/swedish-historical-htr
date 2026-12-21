# Continuity

Active handover. Replace stale lines instead of appending history (keep under ~35 lines).
Sprint history lives in [docs/sprints/README.md](../sprints/README.md); open decisions in [ROADMAP.md](../sprints/ROADMAP.md).

## Active Work
- **Sprints 1.0 + 1.1** (`main` at `41b3513`, everything uncommitted; no sprint branch created yet):
  - `2026-12-21 [DOCS]` Sprint 1.0 workflow foundation `VERIFIED` locally. See [1.0-repository-foundation.md](../sprints/htr/1.0-repository-foundation.md).
  - `2026-12-22 [CODE]` Sprint 1.1: `swedish_htr.ardis` (ingest) and `swedish_htr.ardis_explore` (EDA), 12 tests, `.github/workflows/explore-ardis.yml`, [docs/datasets/ardis.md](../datasets/ardis.md). `[TOOL]` Real-data ingest `ok=True` (10,000 images, 0 unmatched) and idempotent; `verify.py full` passes. See [1.1-ardis-acquisition-exploration.md](../sprints/htr/1.1-ardis-acquisition-exploration.md).
  - Local data lives in ignored `data/ardis/` (~100 MB); safe to delete, the pipeline recreates it.
  - `[USER]` 2026-12-21: dataset for initial work is ARDIS date strings Parts I–III.
  - Next: owner authorizes commit and push, then dispatch `explore-ardis` once to verify it remotely.

## Open Decisions / Blockers
- `[USER-PENDING]` Commit and push of Sprints 1.0 and 1.1 (preferably on branch `sprint/1.1-ardis-acquisition-exploration`).
- `[USER-PENDING]` First experiment: approve PyTorch (CPU) and the proposed design in Sprint 1.1 (digit-sequence model, volume-grouped split).
- `[USER-PENDING]` Evaluation protocol and long-term research question beyond ARDIS (see [ROADMAP.md](../sprints/ROADMAP.md)).
