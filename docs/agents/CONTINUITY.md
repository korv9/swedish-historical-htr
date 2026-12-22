# Continuity

Active handover. Replace stale lines instead of appending history (keep under ~35 lines).
Sprint history lives in [docs/sprints/README.md](../sprints/README.md); open decisions in [ROADMAP.md](../sprints/ROADMAP.md).

## Active Work
- **Sprint 1.4 table extraction** (`VERIFIED`): PR #5 merge approved by `[USER]` 2026-12-22, after the figure layout fix, the overview figure and the README.
  - Local outputs: `data/rotemansarkivet/extraction/`, plus the frozen v1 held-out results in `data/rotemansarkivet/v1-heldout/`.
  - Public figures: `docs/figures/ledger-07393/` (00 overview to 09). They show only the CC BY scan and our geometry, no SwedPop data.
  - The reserved folios 2, 4, 8 and 9 were used once (v1), then inspected. A future held-out test needs other folios or another ledger.
- **Sprint 1.5** (`VERIFIED`, PR #6 on branch `sprint/1.5-robust-segmentation-weak-labels`, delivery approved by `[USER]` 2026-12-22): v3 rows, content flags, blind review tool, acquisition plan.
- **Sprint 1.6** (year recognition, model comparison, generalisation) approved 2026-12-22; no commit, push or merge without approval.
  - Local outputs: `data/rotemansarkivet/extraction-v3/` (review sample in `review/`), `data/rotemansarkivet/study/` (`local/` is SwedPop-derived, restricted), `data/rotemansarkivet/acquisition/candidates-local.md` (restricted).
  - All 07393 folios are seen: every result is development. Folios 11, 12 and 14 were annotated after the v3 freeze, but that is not held out.
- **Sprint 1.3 SwedPop** is merged (PR #4, `e0ce488`) after the publication review. The public docs carry methodology, schema and synthetic ids only; measured findings are local in `data/swedpop/report/`.
- **Sprint 1.2** is merged (PR #3, `046a9f7`). Its test split has been evaluated once per configuration; do not re-evaluate it.
- Local data lives in the ignored `data/` folder:
  - `data/ardis/`: recreatable, except `suspected-label-errors.csv` and `public-redactions.md`. ARDIS ids were removed from public files on 2026-12-22; keep them local.
  - `data/raw/rotemansarkivet/`: CC BY scans, Stockholmskällan post 8502.
  - SwedPop: `data/raw/*.csv`, the documentation PDF and `data/raw/swedpop-codelists/`. Restricted: never commit or upload it, and never print records.

## Open Decisions / Blockers
- `[USER-REVIEW]` Blind review of the 100-cell sample (`python -m swedish_htr.ledger_review serve`). Every `transcription_status` is `unverified` until then; 0 human labels exist.
- `[USER-REVIEW]` Publication review of SwedPop aggregates. The SwedPop terms forbid distributing the data or any part of it to third parties.
- `[USER]` 2026-12-22: ARDIS-trained weights stay unpublished until there is explicit permission or clear terms.
- `[USER]` 2026-12-22: the `ardis-report` artifact of run 50940840263 is deleted (run kept). ARDIS ids remain in Git history; do not rewrite it at this stage. Private record: `data/ardis/historical-exposure.md`.
