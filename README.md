# swedish-historical-htr

Machine learning research on handwritten text recognition (HTR) for historical Swedish archival documents.

The long-term aim is to study computer vision, transfer learning, document analysis and structured information extraction on historical handwritten sources, with reproducible experiments.

## Current state

The repository has the engineering foundation (agent instructions, sprint workflow, tooling, verification) and a validated acquisition and exploration pipeline for the [ARDIS](https://github.com/ardisdataset/ARDIS) historical Swedish handwritten date-string dataset (10,000 year images). There is no model or experiment yet. Model, preprocessing, training and evaluation design are open decisions, listed in [docs/sprints/ROADMAP.md](docs/sprints/ROADMAP.md).

ARDIS is for research use only and may not be redistributed. The data is downloaded on demand and never committed; see [docs/datasets/ardis.md](docs/datasets/ardis.md).

## Getting started

Requires [uv](https://docs.astral.sh/uv/) and Python 3.12+.

```sh
uv sync
uv run python scripts/verify.py quick   # lint, format, docs workflow, fast tests
uv run python scripts/verify.py full    # adds lockfile check, all tests, package build

uv run python -m swedish_htr.ardis          # download, verify and map ARDIS into data/ardis
uv run python -m swedish_htr.ardis_explore  # report, plots and samples in data/ardis/report
```

The same pipeline runs remotely through the manual GitHub Actions workflow `explore-ardis`.

## Layout

| Path | Contents |
|---|---|
| `src/swedish_htr/` | Python package: `ardis` (ingestion), `ardis_explore` (exploratory analysis) |
| `.github/workflows/explore-ardis.yml` | Manual remote ARDIS ingestion and exploration |
| `docs/datasets/` | Dataset documentation |
| `tests/` | pytest suite |
| `scripts/verify.py` | Quick and full verification runner |
| `scripts/check_docs_workflow.py` | Validator for agent instructions, skills and sprint docs |
| `AGENTS.md` | Canonical instructions for coding agents (`CLAUDE.md`, `GEMINI.md` import it) |
| `.claude/skills/` | Portable `sprint`, `project-memory` and `ponytail` skills |
| `docs/engineering.md` | Engineering standards, tooling and verification |
| `docs/sprints/` | Sprint methodology, template, index and roadmap |
| `docs/agents/CONTINUITY.md` | Active session handover |
