# Sprint Index

Chronological index of documented sprints.
For process rules, see [METHODOLOGY.md](METHODOLOGY.md); for the record format, see [TEMPLATE.md](TEMPLATE.md); for open decisions and proposed work, see [ROADMAP.md](ROADMAP.md).

## htr

| Sprint | Title | Status | Delivery Target | Confidence | Merged / PRs | Summary |
|---|---|---|---|---|---|---|
| [1.0](htr/1.0-repository-foundation.md) | Repository Foundation & Engineering Workflow | `VERIFIED` | `local` | `VERIFIED` | [#1](https://github.com/korv9/swedish-historical-htr/pull/1) merged (`d127294`) | Canonical `AGENTS.md` + shims, `sprint` and `project-memory` skills, sprint methodology adapted for ML experiments, uv/Ruff/pytest foundation, `scripts/verify.py` and docs workflow checker. |
| [1.1](htr/1.1-ardis-acquisition-exploration.md) | ARDIS Dataset Acquisition & Exploration | `VERIFIED` | `local` | `VERIFIED` | [#1](https://github.com/korv9/swedish-historical-htr/pull/1) merged (`d127294`), [#2](https://github.com/korv9/swedish-historical-htr/pull/2) basetemp fix; `explore-ardis` CI verified (run 50940840263) | Pinned, verified ARDIS date-string ingestion (10,000 images, 0 unmatched), Left/Right mapping validated against official stats, Part II mojibake repaired, EDA (87 years, volume leakage, 1/104 label error), `explore-ardis` workflow, first-experiment recommendation. |
| [1.2](htr/1.2-baseline-cnn-year-recognition.md) | Baseline CNN & Year Recognition | `VERIFIED` | `pr_merged` | `VERIFIED` | [#3](https://github.com/korv9/swedish-historical-htr/pull/3) merged | Four-head CPU CNN on ARDIS, parish-group split `ardis-v1`: grouped test 91.10 % exact year (baseline 5.08 %), Part III cross-part test 88.55 %, 0 % on unseen years; Rotemansarkivet layout findings. |
| [1.3](htr/1.3-swedpop-exploration-archival-linkage.md) | SwedPop Data Exploration & Archival Linkage | `VERIFIED` | `pr_merged` | `VERIFIED` | [#4](https://github.com/korv9/swedish-historical-htr/pull/4); merge approved after the publication review (2026-12-22) | SwedPop Rotemannen export profiled locally with DuckDB; ROTEMAN_ID = ledger + page + suffix + row + sub-row, verified on ledger 07393 (CC BY scans). Statistics stay local pending publication review. |
