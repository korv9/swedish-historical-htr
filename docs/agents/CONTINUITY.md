# Continuity

Active handover. Replace stale lines instead of appending history (keep under ~35 lines).
Sprint history lives in [docs/sprints/README.md](../sprints/README.md); open decisions in [ROADMAP.md](../sprints/ROADMAP.md).

## Active Work
- **Sprint 1.2 Baseline CNN** (`VERIFIED`, branch `sprint/1.2-baseline-cnn-year-recognition`). Code commit `ccd3379` is pushed; the docs commits are local only. The sprint PR is not opened.
  - `2026-12-22 [TOOL]` CI runs 50942087712 (grouped, test 91.10 %) and 50942099384 (cross-part, Part III test 88.55 %).
  - The test split has been evaluated once per configuration. Do not re-evaluate it after changes.
  - `2026-12-22 [TOOL]` Sprints 1.0/1.1 are merged (PR #1 `d127294`, PR #2 `2d7d02f`), and `explore-ardis` is CI verified (run 50940840263).
- Local data lives in the ignored `data/` folder:
  - `data/ardis/`: recreatable.
  - `data/raw/rotemansarkivet/`: owner PDFs.
  - `data/raw/*.csv` plus the documentation PDF: SwedPop, restricted. Never commit or upload.
- Untracked owner files sit in the repository root: the `SwedPop-*.csv/xlsx` code lists. `/data/` does not cover them; never stage them.

## Open Decisions / Blockers
- `[USER-PENDING]` Approve pushing the docs commits and opening (and merging) the Sprint 1.2 PR.
- `[USER-REVIEW]` Whether trained ARDIS weights may be published. The licence forbids redistribution; status `UNKNOWN`.
