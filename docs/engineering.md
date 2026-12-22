# Engineering Standards

Repository-wide conventions. `AGENTS.md` holds the short version agents load every session; this file is the full reference.

## Tooling

| Concern | Tool | Why |
|---|---|---|
| Python and dependencies | [uv](https://docs.astral.sh/uv/) | One tool for interpreter, virtual environment and a cross-platform lockfile (`uv.lock`). Fast enough that reinstalling from the lock is routine. |
| Lint and format | [Ruff](https://docs.astral.sh/ruff/) | Replaces flake8, isort, pyupgrade and black with one configuration in `pyproject.toml`. |
| Tests | [pytest](https://docs.pytest.org/) | De facto standard; plain `assert`, fixtures, markers for slow tests. |
| Build backend | hatchling | Minimal `src/` layout support without extra configuration. |

Deliberately not added yet: a static type checker (mypy/pyright), pre-commit hooks, CI, and any ML framework. Each is added in the sprint that first needs it; see [ROADMAP.md](sprints/ROADMAP.md).

## Setup

```sh
uv sync                     # create .venv from uv.lock (installs the package and dev tools)
uv run python scripts/verify.py quick
```

`uv` must be on `PATH`. If it was installed with `pip install --user uv`, either add the user scripts folder to `PATH` or call it as `python -m uv`.

## Verification

| Level | Command | Steps |
|---|---|---|
| Quick | `uv run python scripts/verify.py quick` | `ruff check`, `ruff format --check`, docs workflow check, `pytest -m "not slow"` |
| Full | `uv run python scripts/verify.py full` | `uv lock --check`, `ruff check`, `ruff format --check`, docs workflow check, all tests, `uv build` |
| Docs only | `uv run python scripts/check_docs_workflow.py` | Agent shims, skill frontmatter and catalog, sprint operations, sprint metadata and index registration, LF endings, relative links |

Add `--plan` to print the steps without running them. Steps stop at the first failure; each step's full output is written to `tmp/checks/<step>.log` (gitignored). Mark tests that take more than a few seconds with `@pytest.mark.slow` so `quick` stays fast.

## Python Code

- Python 3.12+ (`.python-version`). Package code lives in `src/swedish_htr/`; import it as `swedish_htr`.
- Type-annotate every function signature in `src/` and `scripts/` (Ruff `ANN` rules enforce presence). Prefer `pathlib.Path` over string paths.
- Keep modules small and named by responsibility. No empty modules or placeholder packages.
- Errors: raise specific exceptions with enough context to act on (file, record, value). Catch only what you can handle; never `except Exception: pass`. Validate external input (files, archives, configs) at the boundary.
- Logging over `print` in library code; `print` is fine in scripts and CLIs.

## Configuration & Environment Variables

- Experiment parameters live in version-controlled config files, one per run, not in code constants or command-line history. The config format is chosen with the first experiment.
- Environment variables are for machine-specific values (data root, cache paths, credentials), never for experiment parameters. Read them in one place and fail with a clear message when a required one is missing.
- Local values go in an ignored `.env`; add a committed `.env.example` listing names (no values) when the first variable is introduced.

## Dependencies

- Add with `uv add <pkg>` / `uv add --dev <pkg>`; commit `pyproject.toml` and `uv.lock` together.
- Prefer the standard library and already-installed packages. Each new dependency needs a reason in the sprint doc.
- Heavy ML dependencies (PyTorch, CUDA builds) are pinned through `uv.lock` and the platform-specific index documented in the sprint that adds them.

## Reproducibility & Research Integrity

- Every result is traceable to commit, configuration, data version and split, environment and seeds (see [METHODOLOGY.md §6](sprints/METHODOLOGY.md)).
- Results from uncommitted code are `exploratory`. A result becomes `reproduced` only after a rerun from a clean checkout.
- Tune on validation data only; evaluate the test split once per reported configuration. Report negative and null results.
- Cite datasets, pretrained models and papers used. Respect archive licences and personal-data rules for the documents.

## Artifact Management

- `data/` (raw and derived datasets), `runs/` (per-run outputs) and `models/` (checkpoints) are gitignored, as are checkpoint file types.
- Each run writes to its own directory containing the resolved config, commit SHA, `uv.lock` hash, environment summary, metrics and logs. The tooling for this is built with the first experiment.
- Large artifacts that must be shared go to an external store referenced by path and hash from the sprint doc, never into Git.

## Testing

- Tests live in `tests/` and test behavior, not implementation details.
- Every non-trivial piece of logic (parsers, metrics, data splits) gets at least one test that fails if the logic breaks. Metric implementations are tested against hand-computed values.
- Tests must not need network access, credentials or real archive data; use small synthetic fixtures.

## Documentation

- All docs and code comments in English, UTF-8, LF line endings.
- One fact, one place: link instead of copying. Agent instructions live in `AGENTS.md`; `CLAUDE.md` and `GEMINI.md` only import it.
- Update `README.md` in the same change that alters what it describes.

## Git Workflow

- `main` holds verified work. Do sprint work on a branch named `sprint/<id>-<slug>`, other work on `<type>/<short-description>`.
- Commit messages: imperative subject under ~72 characters, body explaining why.
- Run `verify.py full` before opening a pull request.
- Agents never commit, push, merge or publish without explicit authorization from the owner.
