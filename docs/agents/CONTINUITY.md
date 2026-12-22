# Continuity

Active handover. Replace stale lines instead of appending history (keep under ~35 lines).
Sprint history lives in [docs/sprints/README.md](../sprints/README.md); open decisions in [ROADMAP.md](../sprints/ROADMAP.md).

## Active Work
- **Sprints 1.0 + 1.1** (branch `sprint/1.1-ardis-acquisition-exploration`, commit `1503183`, PR [#1](https://github.com/korv9/swedish-historical-htr/pull/1) open, not merged):
  - `2026-12-22 [TOOL]` `verify.py full` passes locally; real-data ARDIS ingest `ok=True` (10,000 images, 0 unmatched). See [1.1-ardis-acquisition-exploration.md](../sprints/htr/1.1-ardis-acquisition-exploration.md).
  - `2026-12-22 [TOOL]` `explore-ardis` cannot be dispatched before merge (`HTTP 404 ... not found on the default branch`). Remote verification is open.
  - Local data in ignored `data/`: `data/ardis/` (pipeline output, recreatable) and `data/raw/rotemansarkivet/` (two owner PDFs; keep, never commit).
- **Sprint 1.2 Baseline CNN & Year Recognition** (`PLANNED`): plan presented to the owner; no implementation yet.
  - `[USER]` 2026-12-22: CPU-only PyTorch approved; training on GitHub-hosted ubuntu-latest only; no paid GPU; CRNN/CTC/TrOCR out of scope.

## Open Decisions / Blockers
- `[USER-PENDING]` Merge PR #1 (agents never merge), then dispatch `explore-ardis` once to verify Sprint 1.1 remotely.
- `[USER-REVIEW]` Sprint 1.2 plan approval before implementation.
