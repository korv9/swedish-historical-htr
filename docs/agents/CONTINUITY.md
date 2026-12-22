# Continuity

Active handover. Replace stale lines instead of appending history (keep under ~35 lines).
Sprint history lives in [docs/sprints/README.md](../sprints/README.md); open decisions in [ROADMAP.md](../sprints/ROADMAP.md).

## Active Work
- **Sprint 1.4 table extraction** (`VERIFIED`). Branch `sprint/1.4-table-extraction-row-alignment` on `e0ce488`; PR open. `[USER]` Do not merge yet.
  - Local outputs: `data/rotemansarkivet/extraction/`, plus the frozen v1 held-out results in `data/rotemansarkivet/v1-heldout/`.
  - Public figures: `docs/figures/ledger-07393/`. They show only the CC BY scan and our geometry, no SwedPop data.
  - The reserved folios 2, 4, 8 and 9 were used once (v1), then inspected. A future held-out test needs other folios or another ledger.
  - `[USER]` Next: a visual review of the figures and a Sprint 1.5 plan. Sprint 1.5 is not started, and no model training is approved.
- **Sprint 1.3 SwedPop** is merged (PR #4, `e0ce488`) after the publication review. The public docs carry methodology, schema and synthetic ids only; measured findings are local in `data/swedpop/report/`.
- **Sprint 1.2** is merged (PR #3, `046a9f7`). Its test split has been evaluated once per configuration; do not re-evaluate it.
- Local data lives in the ignored `data/` folder:
  - `data/ardis/`: recreatable, except `suspected-label-errors.csv` and `public-redactions.md`. ARDIS ids were removed from public files on 2026-12-22; keep them local.
  - `data/raw/rotemansarkivet/`: CC BY scans, Stockholmskällan post 8502.
  - SwedPop: `data/raw/*.csv`, the documentation PDF and `data/raw/swedpop-codelists/`. Restricted: never commit or upload it, and never print records.

## Open Decisions / Blockers
- `[USER-REVIEW]` Human yes/no review of the crops in `data/rotemansarkivet/extraction/review/`. Every `transcription_status` is `unverified` until then.
- `[USER-REVIEW]` Publication review of SwedPop aggregates. The SwedPop terms forbid distributing the data or any part of it to third parties.
- `[USER]` 2026-12-22: ARDIS-trained weights stay unpublished until there is explicit permission or clear terms.
- `[USER-PENDING]` ARDIS ids remain in Git history and one Actions artifact (ROADMAP). Do not rewrite history without separate approval.
