# Ledger 07393: robust row segmentation and weak-label quality (Sprint 1.5)

Sprint 1.5 follow-up to [ledger-07393-table-extraction.md](ledger-07393-table-extraction.md). Same CC BY scans (Stockholmskällan post 8502), same 15 folios, same classical-CV pipeline. No model was trained.

**Protocol status: every result on this page is a development result on a ledger that has been seen.**
- All 15 folios were inspected during Sprints 1.4 and 1.5, and the reserved v1 folios were used once in Sprint 1.4.
- None of the numbers below is held-out performance.
- "Evaluation" marks folios whose reference was annotated after v3 was frozen. It is a weaker guarantee than an independent test.

Environment for all runs:
- Windows 10, Intel x86-64 CPU, Python 3.12.5, OpenCV 5.1.0, pypdfium2 5.16.0 (dev dependency).
- Base commit `294598d` plus the uncommitted Sprint 1.5 working tree, run on 2026-12-22.

Reproduce:
1. `python -m swedish_htr.ledger_pilot --config configs/ledger_07393_v3.toml`.
2. `python -m swedish_htr.ledger_study {resolution,compare,figures}`.

Outputs go to the gitignored `data/rotemansarkivet/`.

## Methods compared

| Method | What it is | Config |
|---|---|---|
| **v1** | Sprint 1.4 frozen held-out configuration. Results come from `data/rotemansarkivet/v1-heldout/`; folio 2 fails. | Sprint 1.4 |
| **v2** | Sprint 1.4 post-hoc configuration: template columns and DP rows on one band profile. Rerun byte-identical in Sprint 1.5 after the refactor. | `configs/ledger_07393.toml` |
| **v3** | Sprint 1.5 (`detect_rows_v3`). Details below. | `configs/ledger_07393_v3.toml` (`[method] rows = "v3"`) |

v3 works as follows:
1. **Row-number anchors.** v3 finds the printed row numbers left of the column-1 border, then estimates the number-to-ruling offset as the kernel-density mode of (ruling peak − number centre). Each anchor predicts a ruling position, and a soft, capped prior pulls the DP towards it.
2. **Three bands.** The DP runs on three band profiles that stop before scan seams: column 2, columns 5–7 and column 8.
3. **One line per boundary.** Each boundary is a robust line fit over the bands, with a slope shared across the page.
4. **Explicit flags.** v3 flags band disagreement, anchor disagreement, interpolation and date-band-only support.

The v3 row geometry was frozen before the evaluation annotation was made. The sha256 of `ledger_table.py` at the freeze was `8b2ebf87…a696`; only a lint reformat touched the frozen functions afterwards. The cell-level content flags were added after the freeze.

**Disclosures:**
- The offset estimator was revised twice after comparing against the development reference on folios 10 and 13. The median failed on folio 13, and "most evidence" failed on folio 10.
- The second-entry variant was chosen after a comparison against the local SwedPop register (see below).
- All references are agent annotations by Claude, from a single annotator with no human check: the Sprint 1.4 row-number centres (`configs/annotations/ledger-07393-geometry.json`) and the Sprint 1.5 rulings (`configs/annotations/ledger-07393-rulings.json`, uncertainty ±3 px).

## Phase 1: resolution

| Fact | Value | Evidence |
|---|---|---|
| Embedded image | One baseline DCT JPEG per page, RGB, 4:2:0 chroma subsampling, 0.77–1.0 bits per pixel, IJG-equivalent quality ≈ 83 | `ledger_study.jpeg_facts` |
| Effective resolution | 100 ppi relative to the PDF page box; the physical page size is not stated, so true dpi is unknown | page box against pixel size |
| Direct extraction | The pdfium image object equals the OpenCV decode of the embedded stream on 15/15 pages. Sprint 1.4 already uses the embedded JPEG, without resampling. | `resolution.json` |
| Render round trip | A pdfium render at 100 dpi is 1–2 px larger and therefore resampled: PSNR against native 33.8 dB. A 300-dpi render resampled back reaches 42.8 dB. | `resolution.json` |

The detector was run on renders that had been resampled back to native size, so the geometry is comparable. The reference is the row-number reference over 4 folios and 108 rows. Native v2 gets 99/108.

| dpi | Pages failed (of 15) | Rows indexed (of annotated) | Render s/page | Bitmap MB/page |
|---:|---:|---:|---:|---:|
| 50 | 6 | 65/81 | 0.05 | 3.8 |
| 75 | 0 | 93/108 | 0.06 | 8.6 |
| 100 | 2 | 95/108 | 0.05 | 15.4 |
| 150 | 0 | 94/108 | 0.09 | 34.6 |
| 200 | 0 | 97/108 | 0.14 | 61.4 |
| 300 | 0 | 100/108 | 0.22 | 138.2 |

**Conclusion.**
- Rendering above 100 ppi interpolates the same JPEG and adds no information.
- The differences between rows come from resampling, not from detail: rows shift by up to 24–34 px against the embedded image, which shows that v2 is brittle to resampling.
- Handwriting preservation was judged visually only (`resolution_comparison.jpg`). 50 dpi visibly loses stroke detail. 150 and 300 dpi look like smoothed copies of native.
- Use the embedded JPEG. A higher-resolution source would need new scans from the archive (see the [acquisition plan](rotemansarkivet-acquisition-plan.md)).

## Phase 2: strike-through detection

The Sprint 1.4 failure: when an entry is struck through 4–9 px above a faint or dotted ruling, the strike is the strongest horizontal line, and the v2 DP follows it. Folio 2 rows 23–26 and most of folio 10 show this.

Detectors were tested on the v2 boundaries. "Wrong" means more than 4 px from the reference ruling.

| Detector | Development (54 boundaries, 16 wrong): precision / recall | Evaluation (59, 12 wrong): precision / recall |
|---|---|---|
| slope deviation from page slope > 0.006 | 0.60 / 0.19 | 0.80 / 0.33 |
| no column-8 ruling near the boundary | 1.00 / 0.19 | 0.80 / 0.33 |
| column-8 band disagrees by > 3 px | 0.20 / 0.06 | — / 0.00 |
| row-number anchor disagrees by > 6 px | 1.00 / 0.50 | 1.00 / 0.58 |
| any of the above | 0.67 / 0.75 | 0.82 / 0.75 |

The most reliable evidence is the printed row number: a strike stroke does not move it. Neighbouring-column consistency helps less, because strikes often run across columns 1–7. Column 8 helps where the strike stops before it.

v3 therefore does not try to remove strikes. Instead:
- The row numbers predict the ruling, and the DP prefers it.
- `anchor_disagreement` flags the boundary when the evidence still disagrees.
- The cell's `quality_flags` keep `struck_through_line` as a content flag. Crops are never erased or inpainted.

On folio 2 rows 23–26, the deviation from the row-number reference falls from 14.5–20.5 px (v2) to 1.9–6.0 px (v3).

## Phase 3: row boundaries (v1 / v2 / v3)

Only directly comparable metrics are shown: same cells, same reference, same 4 px threshold.

| Metric | Reference, folios | v1 | v2 | v3 |
|---|---|---:|---:|---:|
| Pages processed | all 15 | 14 | 15 | 15 |
| Rows correctly indexed | row numbers, 2/4/8/9 (108 rows) | 76/81 (3 folios) | 99/108 | 101/108 † |
| Boundary error mean / max (px) | rulings, development 10 and 13 (55) | 2.27 / 7.7 | 2.27 / 7.7 | 0.65 / 3.0 |
| Boundaries > 4 px | same | 16 | 16 | 0 |
| Cell row-interval IoU (mean) | same, 53 cells | 0.910 | 0.910 | 0.971 |
| Wrong cells, of which accepted | same | 19, 19 accepted | 19, 19 accepted | 0 |
| Boundary error mean / max (px) | rulings, **evaluation after freeze** 11, 12 and 14 (61) | 1.79 / 10.7 | 1.79 / 10.7 | 0.52 / 5.1 |
| Boundaries > 4 px | same | 12 | 12 | 2 |
| Cell row-interval IoU (mean) | same, 57 cells | 0.931 | 0.931 | 0.983 |
| Wrong cells, of which accepted | same | 13, 12 accepted | 13, 12 accepted | 1, 1 accepted |
| Time per page (s) | all 15, local CPU | — | 1.33 | 1.57 |

† Circular for v3, which uses the row numbers.

v1 and v2 are identical on folios 10–14; they differ only on the reserved folios.

The two v3 boundaries over 4 px are:
- **Folio 14 B27** (+5.1 px): the bottom edge, where the last ruling meets the page edge.
- **Folio 12 B19** (−5.0 px).

Neither was flagged, so v3 still has false acceptances, just far fewer (1/57 against 12/54).

Truncated handwriting is reported per cell as `truncated_top`, `truncated_bottom` or `truncated_side`. A connected component counts when it has 40–95 % of its pixels inside the crop and crosses a crop edge. These are content flags and do not change the geometry status.

## Phase 4: more than one person per row

- **Image signal.** `possible_second_entry` fires when handwriting covers at least 30 % of the date columns (4–6) in the zone 3–16 px below the lower ruling. This is where clerks wrote a second person in a smaller hand.
- **Result.** The flag fires on 42 of 405 cells.
- **Register check.** The register sub-row count was used only as a separate consistency check, and its result is kept in a local, restricted file (`data/rotemansarkivet/study/local/`). It was consulted once to choose between two variants. Removing strike strokes before measuring lost most struck second entries and was reverted, so the check is not independent.
- **No automatic split.** Rows are never split automatically. A flagged row stays one cell; the `possible_second_entry` content flag marks it as unresolved for review.
- **Failure modes.** The flag also fires on long descenders, strike strokes and a ruling the fit misses. `multi_person_rows.jpg` shows the range of coverage from 0.825 down to 0.325.

## Phase 5: blind review and sample

`python -m swedish_htr.ledger_review {sample,serve,report}` (local only, stdlib HTTP server on 127.0.0.1).

**Review flow:**
1. The reviewer sees the crop and the surrounding rows.
2. The reviewer records geometry (correct row, cut off, wrong row, unsure) and a transcription, or marks the cell illegible or empty.
3. Only after that assessment is stored does the server reveal the registered year, and the reviewer then records agreement separately.
4. Each event goes to an append-only JSONL log with a pseudonymous id and a UTC timestamp. Several reviewers per cell are supported.

**Sample:** 100 non-empty v3 cells, seed 20261223, written to `data/rotemansarkivet/extraction-v3/review/sample.csv`.
- **Strata.** A cell with several flags goes to the first matching stratum, in priority order: possible second entry, uncertain geometry, truncated, struck through, faint, clean.
- **Allocation.** Allocation is equal, capped by stratum size. Each row stores its stratum size, stratum sample, inclusion probability and weight, plus every flag.
- **Estimation.** Estimates are stratified (weighted by stratum size), with Wilson intervals per stratum.

| Stratum | Sampled / population |
|---|---:|
| possible second entry | 19 / 42 |
| uncertain geometry | 15 / 15 |
| truncated | 20 / 115 |
| struck through | 19 / 36 |
| faint | 7 / 7 |
| clean | 20 / 127 |

**Human annotations: 0.** No transcription or label has been independently verified. The registered years remain weak labels.

## Phase 8: figures

The figures are in `docs/figures/ledger-07393/sprint-1.5/`. They show only the CC BY scan, our geometry and our ruling annotation, with no register data. Each one carries the credit line and its modifications.

| Figure | Shows |
|---|---|
| `strike_before_after.jpg` | v2 (red) and v3 (green) boundaries on folio 10 B2–B9 and folio 2 B20–B27 |
| `confidence_vs_error.png` | Geometric confidence against the larger boundary error, v2 and v3 |
| `coverage_vs_filtering.png` | Cells kept against the confidence threshold; v3 candidate funnel |
| `accepted_rejected_crops.jpg` | Random v3 crops by status and content flag |
| `multi_person_rows.jpg` | Second-entry flag examples across its coverage range |
| `resolution_comparison.jpg` | Native JPEG against 50, 150 and 300 dpi renders |

v3 candidate funnel (all 15 folios, image-only filters):

| Filter | Cells |
|---|---:|
| All cells | 405 |
| Geometry consistent | 380 |
| With ink | 323 |
| No possible second entry | 285 |
| Not truncated | 170 |
| No strike line in the row | 134 |

The truncation flag removes the most cells. It is deliberately sensitive, and its precision has not been measured.

Two further gaps:
- **Confidence is a poor filter.** v3 confidence ranges only from 0.9 to 1.0 on the referenced cells. The filtering threshold buys almost nothing, and the useful filters are the explicit flags.
- **Folios 5 and 8 have no ruling reference.** Folio 5 has every entry struck so the rulings could not be separated, and folio 8 has grey pencil strikes. Folio 2 is referenced only through its row numbers.
