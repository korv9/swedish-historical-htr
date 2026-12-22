# Roadmap

Proposed future work. Every entry is **`OPEN`** (a decision the owner has not made) or **`PROPOSED`** unless the repository owner explicitly marks it **`APPROVED`**. Nothing below is committed scope.

## Decisions

| Area | Question for the owner | Depends on | Status |
|---|---|---|---|
| Initial dataset | ARDIS date strings, Parts I–III ([docs/datasets/ardis.md](../datasets/ardis.md)) | — | `APPROVED` (`[USER]` 2026-12-21) |
| Research question | Which capability does the project demonstrate beyond ARDIS (line-level HTR, page-level transcription, structured field extraction)? | — | `OPEN` |
| Further source material | Which other collections, periods and document types, under which licences and personal-data constraints? Sprint 1.3 proposes Rotemannen ledgers linked through ROTEMAN_ID (candidates in [swedpop.md](../datasets/swedpop.md#ledgers-to-acquire-next)) | Research question | `OPEN` |
| SwedPop publication review | May SwedPop aggregate statistics be published (SwedPop terms forbid distributing the data or any part of it)? The public Sprint 1.3 docs (method, schema, synthetic ids) were reviewed and approved 2026-12-22; aggregates stay local. Stockholmskällan post 8502 scans are CC BY (decided 2026-12-22) | Owner review | `OPEN` (aggregates) |
| ARDIS identifier exposure | Tracked files clean since 2026-12-22. The `ardis-report` artifact of run 50940840263 was deleted on 2026-12-22 (run kept), and default uploads no longer carry image ids. Real ids with labels remain in Git history (commits `1503183`, `d8227f3`, `ccd3379`); `[USER]` no history rewrite at this stage | Owner approval for a rewrite | `OPEN` (rewrite deferred) |
| Evaluation protocol | Metrics, splits and baselines. Sprint 1.2 used parish-group split `ardis-v1`, training-split baselines, exact accuracy, digit error rate, per-position accuracy and validation-only selection (`[USER]` approved for 1.2). Adopt as the project default? | — | `OPEN` |
| Model approach | First experiment: small CNN with four digit heads (`[USER]` 2026-12-22). CRNN+CTC and TrOCR are later candidates | Evaluation protocol | `APPROVED` for Sprint 1.2 |
| ML framework | PyTorch, CPU-only wheel, training on GitHub-hosted ubuntu-latest; no paid GPU | — | `APPROVED` (`[USER]` 2026-12-22) |
| Compute | GitHub-hosted ubuntu-latest, CPU only, no external GPU (constraint given in Sprint 1.1) | — | `APPROVED` (`[USER]` 2026-12-21) |
| Experiment tracking | Plain run directories, or a tracking tool once experiments exist? | First experiment | `OPEN` |

## Proposed Work

| Priority | Opportunity | Value | Dependencies & Risks | Status |
|---|---|---|---|---|
| **P1** | Year model for pre-1891 dates (Rotemansarkivet: 1796–1883 birth years, 2-digit move dates) | ARDIS model has never seen 17xx/1800–1889 digit pairs | Needs labelled or synthetic data | `PROPOSED` |
| **P1** | Pilot row/cell alignment on ledger 07393 paired with ROTEMAN_ID registered years: first image-aligned weak labels | Turns SwedPop weak labels into an evaluation set | Classical CV; CC BY scans | `DONE` (Sprint 1.4, local) |
| **P1** | Blind review of the Sprint 1.5 stratified sample (100 v3 cells, `ledger_review serve`) | First measured weak-label and geometry reliability, weighted to the 405 cells | A reviewer who can read 19th-century hand; SwedPop data stays local | `PROPOSED` (tool ready, Sprint 1.5) |
| **P1** | Strike-through guard and sub-row splitting in the row detector | Removes the main undetected geometry failure | Needs more annotated folios | `DONE` as v3 row-number anchors and flags (Sprint 1.5, development results); sub-rows flagged, not split |
| **P2** | Extend extraction to further ledgers (in- and out-of-distribution candidates, Sprint 1.3) | Generalisation and a larger evaluation set | Volumes must be obtained from Stadsarkivet; licence per item. Plan and unsent draft request: [rotemansarkivet-acquisition-plan.md](../datasets/rotemansarkivet-acquisition-plan.md); Stadsarkivet databases closed until spring 2027 | `PROPOSED` |
| **P2** | Repeat Sprint 1.2 runs with more seeds and epochs | Spread and convergence evidence | CI time only | `PROPOSED` |
| **P2** | Continuous integration running `scripts/verify.py full` on pull requests | Verification no longer depends on the local machine | Needs a first pushed branch | `PROPOSED` |
| **P3** | Label-noise audit of a larger stratified sample | Bounds evaluation error | Manual effort | `PROPOSED` |
