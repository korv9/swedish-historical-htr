# swedish-historical-htr

Machine learning research on handwritten text recognition (HTR) for historical Swedish archival documents. The code recognises handwritten years on the ARDIS benchmark and locates handwritten fields in scanned 19th-century Swedish population registers; reading those register fields has not yet been validated. Everything runs on a CPU and is reproducible from versioned configs.

![From a scanned register page to extracted birth-year cells](docs/figures/ledger-07393/00_overview.jpg)

## Results so far

| Sprint | Task | Result | Evaluation |
|---|---|---|---|
| [1.2](docs/sprints/htr/1.2-baseline-cnn-year-recognition.md) | Read handwritten years ([ARDIS](https://github.com/ardisdataset/ARDIS) date strings) with a four-head CNN | **91.10 %** exact year (1,362 / 1,495), 95 % CI 89.55–92.44 | Held-out test split grouped by parish (`ardis-v1`), single seed |
| [1.4](docs/sprints/htr/1.4-table-extraction-row-alignment.md) | Locate the table grid and cut out the birth-year cell of each row (Stockholm register, ledger 07393) | **v1:** 76 / 81 rows indexed correctly on the 3 reserved folios it processed; it failed on the 4th (0 / 27, header not found) | **Held out:** 4 reserved folios, code frozen before the run, annotations by the agent (not yet checked by a human) |
| 1.4 | Same, after fixing the v1 failure | **v2:** 4 / 4 folios, 99 / 108 rows; 405 cells from all 15 folios | **Post hoc, not held out:** the reserved folios had been inspected |
| [1.5](docs/sprints/htr/1.5-robust-segmentation-weak-labels.md) | Row boundaries robust to strike-throughs (printed row numbers as anchors), flags for truncated and two-person rows | **v3:** boundaries > 4 px from the ruling 2 / 61 (v1 and v2: 12 / 61); wrongly accepted cells 1 / 57 (v1 and v2: 12 / 54) | **Development, not held out:** every folio had been seen; folios annotated by the agent after v3 was frozen; no human verification |

- 1.4 measures geometry only. No cell has been transcribed. Birth years in the matching SwedPop register record are weak labels: none is verified, and that linkage data stays local.
- Known 1.4 failures: strike-throughs read as rulings, two people written in one row, and the bottom row at the image edge ([details](docs/datasets/ledger-07393-table-extraction.md#phase-6-evaluation)). Sprint 1.5 fixes the first and flags the second without splitting rows ([details](docs/datasets/ledger-07393-v3-segmentation.md)).

| Reconstructed grid (v2) | Extracted birth-year cells (v2) |
|---|---|
| <img src="docs/figures/ledger-07393/04_reconstructed_grid.jpg" width="420" alt="Ledger page with detected column lines and row boundaries"> | <img src="docs/figures/ledger-07393/07_extracted_cells.jpg" width="420" alt="The 27 extracted birth-year cells of folio 5"> |

Figures: Stockholms stadsarkiv, Rotemansarkivet, via Stockholmskällan (post 8502), [CC BY](docs/datasets/rotemansarkivet.md#source-licence-and-attribution). We cropped and scaled the scans, and the overlays are our annotations. Each figure lists its own changes. The figures use folio 5, a development page that was not reserved for evaluation.

## Data and licences

- ARDIS is for research use only and may not be redistributed. The pipeline downloads it on demand and never commits it ([docs/datasets/ardis.md](docs/datasets/ardis.md)). Model weights trained on it are not published.
- SwedPop register data ([docs/datasets/swedpop.md](docs/datasets/swedpop.md)) stays local: no records, aggregates or linkage results are committed.
- Open model and data decisions are listed in [docs/sprints/ROADMAP.md](docs/sprints/ROADMAP.md).

## Getting started

Requires [uv](https://docs.astral.sh/uv/) and Python 3.12+.

```sh
uv sync
uv run python scripts/verify.py quick   # lint, format, docs workflow, fast tests
uv run python scripts/verify.py full    # adds lockfile check, all tests, package build

uv run python -m swedish_htr.ardis          # download, verify and map ARDIS into data/ardis
uv run python -m swedish_htr.ardis_explore  # report, plots and samples in data/ardis/report
uv run python -m swedish_htr.year_cnn --run-dir runs/<name> --smoke   # train/evaluate the year CNN
uv run python -m swedish_htr.ledger_pilot                         # Sprint 1.4: ledger 07393 table extraction (local data)
```

The same steps run remotely through the manual GitHub Actions workflows `explore-ardis` and `train-ardis-cnn` (CPU, ubuntu-latest).

## Layout

| Path | Contents |
|---|---|
| `src/swedish_htr/` | Python package: `ardis` (ingestion), `ardis_explore` (exploratory analysis), `splits`, `year_metrics`, `year_cnn` (Sprint 1.2 baseline), `swedpop`, `swedpop_explore` (Sprint 1.3, local restricted data), `ledger_table`, `ledger_pilot` (Sprint 1.4 table extraction) |
| `configs/` | Training configs and versioned split files |
| `.github/workflows/` | Manual remote ARDIS exploration and year-CNN training |
| `docs/datasets/` | Dataset documentation |
| `tests/` | pytest suite |
| `scripts/verify.py` | Quick and full verification runner |
| `scripts/check_docs_workflow.py` | Validator for agent instructions, skills and sprint docs |
| `AGENTS.md` | Canonical instructions for coding agents (`CLAUDE.md`, `GEMINI.md` import it) |
| `.claude/skills/` | Portable `sprint`, `project-memory` and `ponytail` skills |
| `docs/engineering.md` | Engineering standards, tooling and verification |
| `docs/sprints/` | Sprint methodology, template, index and roadmap |
| `docs/agents/CONTINUITY.md` | Active session handover |
