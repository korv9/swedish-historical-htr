# Ledger 07393: table extraction and archival row alignment (Sprint 1.4 pilot)

This is a classical computer-vision pipeline. It reconstructs the printed table of a Rotemansarkivet ward ledger and extracts the handwritten birth-year cell (column 4) of each printed row. Each cell can then be linked to SwedPop records through `ROTEMAN_ID`.

Sprint 1.5 follow-up (v3 rows, strike-through flags, content flags, blind review): [ledger-07393-v3-segmentation.md](ledger-07393-v3-segmentation.md).

- Code: [ledger_table.py](../../src/swedish_htr/ledger_table.py) (computer vision) and [ledger_pilot.py](../../src/swedish_htr/ledger_pilot.py) (run, alignment, evaluation, figures).
- Configuration: [configs/ledger_07393.toml](../../configs/ledger_07393.toml).
- Annotation: [configs/annotations/ledger-07393-geometry.json](../../configs/annotations/ledger-07393-geometry.json).

**Public version.**
- The scans are CC BY ([rotemansarkivet.md](rotemansarkivet.md#source-licence-and-attribution)).
- Everything below is geometry measured on them, or our own annotation.
- SwedPop-derived results (record counts, linkage, registered years, the review sheet) are written only to the gitignored `data/rotemansarkivet/extraction/`.
- No recognition model is trained or used. Nothing in the pipeline reads handwriting.

```sh
uv run python -m swedish_htr.ledger_pilot            # all folios; SwedPop alignment if data/raw exists
```

A run takes about 40 s. It writes the following to `data/rotemansarkivet/extraction/`:
- `cells.csv`, `pages.json` and `crops/{original,preprocessed}/`: geometry only.
- `evaluation.json`, which also records code hashes and git state.
- `figures/public/` (copied to [docs/figures/ledger-07393/](../figures/ledger-07393/)).
- Local only: `alignment.csv`, `linkage.json`, `unmatched_cells.csv`, `review/` and `figures/local/`.

## Phase 1: Document Analysis

**Images.**
- Each PDF page holds exactly one embedded RGB JPEG, at about 100 dpi.
- The pipeline extracts it byte for byte, with no re-rendering, so the original pixels are preserved.
- PDF page 1 is the cover. PDF page *k* + 1 is original folio *k* (Sprint 1.3).
- Orientation is upright on all pages, and spreads are 3,298–3,546 × 1,451–1,482 px.

**Layout.**
- **Same printed form on every spread:** 41 columns and 27 rows. Columns 1–8 sit on the left page.
- **Header:**
  - A top double rule sits at about y = 90.
  - The header bottom rule `B0` lies 110–120 px below it.
  - Row 1 is taller (about 58 px) than rows 2–27, which have a pitch of 45–46 px.
- **Rulings are not uniform.** The printed row rulings are solid on the early folios and **dotted** on the later ones. Some solid lines are handwritten household separators drawn over the rulings.
- **Writing position.** Clerks write each entry *on the lower ruling of its row*. Descenders reach about 12 px below that ruling, and the previous row's descenders reach into the top of the next row.
- **Printed row numbers** sit in the left margin, just above each lower ruling. They are the anchors for the independent annotation.

**Scan geometry.**
- **Strips.** Each page half was scanned in two overlapping strips. The left-page seam is at x ≈ 1,120–1,200, and the halves are offset vertically by 3–9 px (the duplicated running title shows this). The gutter is at x ≈ 1,640–1,800.
- **Birth-year column.** Columns 1–8, including the birth-year column, lie entirely in the first strip, so the pilot never crosses a seam.
- **Skew.**
  - Vertical rulings lean by −0.66° to +0.95°. Fitted horizontal rulings lean −0.65° to +0.32°.
  - The signs are mostly opposite, as expected for a rotation.
  - The magnitudes differ by up to 0.3°, which is about one step of the coarse horizontal estimate. That estimate comes from two bands about 175 px apart, with integer peak positions. So residual shear or page curl is possible, but not established.
  - The pipeline fits every ruling as its own line instead of deskewing globally, which handles both cases.

Per page (v2 run; see Phase 6 for v1/v2):

| Folio | PDF page | Split | Size (px) | Skew vert. / horiz. (°) | Seam / gutter candidates (x) | Pitch (px) | Boundaries with ruling evidence | Cells self-consistent / uncertain | Empty | Struck | Flags |
|---:|---:|---|---|---|---|---:|---:|---|---:|---:|---|
| 1 | 2 | development | 3298×1451 | -0.142 / 0.0 | 1160, 1640, 2160, 2920, 2960 | 46 | 27/28 | 26 / 1 | 1 | 6 | B27 interp. |
| 2 | 3 | evaluation | 3492×1480 | -0.022 / 0.0 | 1720, 1760, 3160 | 45 | 26/28 | 24 / 3 | 1 | 6 | B21 interp.; B22 interp.; v1: header anchor failed |
| 3 | 4 | development | 3498×1471 | 0.404 / -0.324 | 1200, 1760, 1800, 1840 | 46 | 28/28 | 27 / 0 | 1 | 9 | — |
| 4 | 5 | evaluation | 3492×1469 | 0.164 / -0.0 | 1720, 1760, 1800, 2600 | 46 | 26/28 | 24 / 3 | 3 | 4 | B7 interp.; B27 interp. |
| 5 | 6 | development | 3474×1469 | -0.251 / 0.324 | 1160, 2280, 3280 | 45 | 27/28 | 26 / 1 | 0 | 12 | B27 interp. |
| 6 | 7 | development | 3460×1465 | -0.218 / 0.0 | 1200, 1720, 2280, 2320, 2360, 2720, 2760, 3120 | 46 | 28/28 | 27 / 0 | 0 | 9 | — |
| 7 | 8 | development | 3478×1475 | -0.065 / -0.0 | 1200, 1480, 1720, 3120, 3160 | 45 | 27/28 | 26 / 1 | 1 | 1 | B27 interp. |
| 8 | 9 | evaluation | 3444×1471 | -0.655 / 0.322 | 1160, 1680 | 46 | 26/28 | 23 / 4 | 1 | 12 | B10 interp.; B12 interp. |
| 9 | 10 | evaluation | 3486×1475 | 0.218 / -0.326 | 1040, 1760 | 45 | 28/28 | 27 / 0 | 1 | 7 | — |
| 10 | 11 | development | 3492×1482 | 0.262 / -0.326 | 1760, 2320 | 45 | 28/28 | 27 / 0 | 1 | 6 | — |
| 11 | 12 | development | 3480×1474 | 0.284 / -0.326 | 1120, 1160, 1760, 2280 | 45 | 28/28 | 26 / 1 | 0 | 8 | col 4 in 3/4 bands |
| 12 | 13 | development | 3460×1464 | 0.742 / -0.646 | 2280 | 45 | 25/28 | 22 / 5 | 5 | 4 | B1 interp.; B24 interp.; B27 interp. |
| 13 | 14 | development | 3536×1468 | 0.949 / -0.63 | — | 46 | 28/28 | 27 / 0 | 9 | 5 | col 0 in 3/4 bands |
| 14 | 15 | development | 3530×1470 | 0.633 / -0.315 | 2360 | 46 | 28/28 | 27 / 0 | 19 | 4 | — |
| 15 | 16 | development | 3546×1478 | 0.808 / -0.63 | 1800 | 46 | 28/28 | 27 / 0 | 19 | 2 | — |

The seam/gutter column comes from `seam_offsets`, which finds vertical shifts in the ruling profile between neighbouring 40 px strips. The candidates are noisy; the gutter, at about 1,640–1,800, shows on most pages. *Struck* counts cells whose row has a long horizontal stroke through column 1.

## Phase 2: Preprocessing (Compared on Development Folios Only)

| Approach | Result | Decision |
|---|---|---|
| Grayscale + **adaptive Gaussian threshold** (block 31, C 10) | Rulings and ink survive uneven paper tone and gutter shadow | used |
| Global **Otsu** threshold | Row boundaries with ruling evidence: 267 of 308 with bridging, 150 without; 1 and 3 pages failed outright | rejected |
| Morphological opening, 40 px horizontal / vertical kernels | Clean ruling masks on solid-ruled folios. **Removes the dotted rulings** of later folios: 203 of 308 boundaries with evidence | extended by bridging |
| **Horizontal closing (9 px) before the opening** | Bridges dotted rulings: 302 of 308 boundaries with evidence | used for detection. Not used to remove rulings from cells, because it also merges handwriting |
| Global deskew (Hough median angle) | Noisy per-page estimates (0.1° Hough bins, few long segments); vertical and horizontal estimates differ by up to 0.5° | not used: each ruling is fitted locally instead |
| Perspective correction | Applied per cell: the 4 fitted corners are rectified into the preprocessed crop | per cell |
| Background flattening (division by a 25 px closing) | Even paper tone with stroke grey levels preserved; used for preprocessed crops | used |
| Connected components / noise reduction | Not needed for grid finding. Ink is measured as the share of binarised pixels in the writing band, excluding a 7 px strip along every fitted ruling | — |

Originals are never modified: the pipeline reads the PDF, and crops copy pixels.

## Phase 3: Table Structure Recognition

1. **Columns.**
   - A template of the 8 boundaries of columns 1–8 is matched to the vertical-ruling profile in 4 horizontal bands. Offsets are measured relative to the 1|2 rule: −618, 0, 93, 125, 173, 220, 246 and 273 px.
   - Each boundary is refined to the nearest peak (±6 px) and fitted as `x = a + b·y`.
   - Column 4, the birth year, lies between boundaries 3 and 4, about 48 px wide.
2. **Header anchor.** `B0` is the strongest rule 100–130 px below the strongest pair of rules 15–25 px apart in the top 400 px.
3. **Rows.**
   - Ruling profiles come from two bands with little handwriting: column 2, and columns 5–7.
   - Dynamic programming places `B1`…`B27` all at once. It maximises the ruling evidence minus a quadratic penalty on deviation from the page pitch, which is estimated by autocorrelation; the first row is expected at 58 px.
   - Each boundary is then refined per band (±3 px) and fitted as `y = a + b·x`.
4. **Validation constraints, not forced geometry.**
   - A boundary with no ruling evidence in either band is kept, but flagged as interpolated.
   - A cell is **self-consistent** (`geometric_status = verified`) only if its confidence is at least 0.8. That requires both boundaries to be measured, column-fit residuals ≤ 3 px and a row height within 6 px of the pitch.
   - Otherwise the cell is `uncertain`. Cells outside the image are `rejected`.

Earlier designs and why they changed (development folios):
- Greedy row tracking from the header drifted onto strike-throughs and lost rulings on dotted folios.
- A quadratic consistency filter helped, but did not fix the dotted folios.
- Dynamic programming replaced both.

## Phase 4: Cell Extraction

There is one record per printed row and folio: 15 × 27 = 405 cells, in `cells.csv`. Each record holds:
- document id, original page (folio), PDF page, printed row and column id (`4_birth_year`);
- the bounding box and the 4-corner quad;
- the method (`template-columns+dp-rows/v2`), geometric confidence, status and quality flags;
- the ink and red-ink fractions;
- paths to the original crop (untouched pixels) and the preprocessed crop (rectified, grayscale, background-flattened).

The crop band runs from 8 px below the upper ruling to 14 px below the lower ruling, plus 8 px horizontally. It follows the writing position found in Phase 1.

**Quality flags:**
- `empty`: ink fraction < 0.012. On the development folios, empty cells measured ≤ 0.008 and written cells ≥ 0.020.
- `faint_or_overflow`: ink fraction 0.012–0.025.
- `struck_through_line`.
- `red_overlay`.
- Interpolated boundaries.
- Row height and column residual.

## Phase 5: SwedPop Alignment (Method; Results Local)

Each SwedPop record of ledger 07393 is linked through `ROTEMAN_ID` (page, suffix, row, sub-row) to the cell (folio, printed row). The link is never forced to be one-to-one. Each record carries three independent statuses and one combined label:

| Status | Values |
|---|---|
| `geometric_status` | `verified` (self-consistent), `uncertain`, `rejected`, `none` |
| `register_status` | `linked`, `ambiguous` (several records on one printed row, or a record on an empty cell), `unmatched` (page suffix, page not scanned, row out of range, page or cell failed) |
| `transcription_status` | `unverified` for every record. Set only by an independent human review |
| `validation_status` | `rejected` / `unmatched` / `ambiguous` / `register_linked` / `geometrically_verified` |

- **Sub-rows** share one crop and are always `ambiguous`; the crop is not split. Crossed-out entries are flagged, not dropped: a struck line is a person who moved out or died, and is still a valid record.
- **The other direction.** Cells with ink but no record are listed separately (`unmatched_cells.csv`). They include overflow from a neighbouring row, lines without a record (for example a property owner) and bottom-edge artefacts.
- **SwedPop birth years are weak reference labels.** They are harmonised per person ([swedpop-archival-linkage.md](swedpop-archival-linkage.md#reconstructing-registered-birth-years-per-page)), and no model output is used to confirm them.
- **Review with minimal transcription.** The local `review/review.html` and `review/review.csv` show each crop next to its registered year, ambiguous and uncertain cases first. The reviewer only decides *agree / disagree / illegible / other row*: comparing four digits with a given value, not transcribing. Only that decision may set `transcription_status`.

## Phase 6: Evaluation

**Protocol.**
- Four folios (2, 4, 8, 9) were drawn before any tuning: `sorted(random.Random(20261222).sample(range(1, 16), 4))`.
- They were then annotated from raw crops with pixel rulers, with no pipeline output shown:
  - 27 printed row-number centres each (uncertainty about ±5 px);
  - the column-4 borders at the top and bottom (±3 px).
- The annotator is the agent, not a human. A human check of the annotation is still open.
- **Primary criterion** (fixed before the run): the row-*k* number centre lies inside the detected row *k*, between `B(k−1)` and `B(k)` + 3 px.
- **Post-hoc secondary criterion:** the nearest detected boundary to the number centre is `B(k)`. This is the off-by-one test.

| Run | Folios processed | Rows correctly indexed (primary) | Nearest boundary correct (post-hoc) | Rows with boundary > 10 px from the page offset | Column-4 border error |
|---|---|---|---|---|---|
| **v1, held out** (code frozen before the run) | 3 / 4 (folio 2 failed: header anchor) | **76 / 81** (93.8 %); 0 / 27 on folio 2 | 81 / 81 | 3 / 81 | mean 1.6 px, max 4.1 px (n = 10) |
| v2, post-hoc (header rule fixed after v1) | 4 / 4 | 99 / 108 | 108 / 108 | 10 / 108 (4 > 15 px) | mean 1.7 px, max 4.1 px (n = 14) |

- v1 and v2 give identical results on the 11 development folios: 288 self-consistent and 9 uncertain cells.
- **v2 is not a held-out result.** The four folios were inspected after v1.

**Coverage, v2, all 15 folios.** Coverage is not accuracy; the accuracy figures are the ones above.

| Measure | Value |
|---|---|
| Pages processed | 15 / 15 (v1: 14 / 15) |
| Row boundaries with ruling evidence | 408 / 420 |
| Column boundaries found | 120 / 120 (2 found in 3 of 4 bands) |
| Cells extracted | 405 / 405: 386 self-consistent, 19 uncertain, 0 rejected |
| Cells with ink / empty | 343 / 62 |
| Register linkage, ambiguous and unmatched rates | in the local `linkage.json` (SwedPop-derived) |

**Failure cases:**
- **Header anchor (v1, folio 2).** The top double rule is 17 px apart, while v1 expected 18–24 px anywhere on the page. A spurious pair further down was taken instead, so the page failed. v2 picks the strongest pair 15–25 px apart in the top 400 px.
- **Strike-throughs taken as rulings (folio 2, rows 23–26).**
  - The rulings there are faint, and every entry is struck through with a line that crosses the date columns. Dynamic programming placed `B23`–`B26` on the strike lines, 13–19 px above the true rulings.
  - Row indexing stays correct, but those crops lose descenders and gain the previous row's lower half.
  - **The cells still pass the self-consistency check**, so geometric confidence does not detect this case.
- **Folio 4.** Its row-number centres sit about 4 px lower relative to the rulings than on other folios. Five centres fall 1–8 px below the detected boundary, which fails the primary criterion, though the nearest boundary is correct. Column-4 top border error is 3–4 px.
- **Bottom row.** `B27` is often interpolated where the table meets the image edge. Ink found in row 27 can come from the dark scan border.
- **Red ink.** The HSV red flag fires rarely (3 cells), although red pencil strokes are common. The thresholds miss the dull red; the flag is unreliable.
- **Multi-person rows.** Two persons are written in one printed row (sub-rows), and the crop holds both.

## Phase 7: Visualisations

The ten publication-safe figures are in [docs/figures/ledger-07393/](../figures/ledger-07393/). They show folio 5 (PDF page 6) and use only the CC BY scan plus our geometry. No SwedPop value, count or status appears in them. `python -m swedish_htr.ledger_pilot` regenerates them in `data/rotemansarkivet/extraction/figures/public/`.

**Attribution.** Source: Stockholms stadsarkiv, Rotemansarkivet, via Stockholmskällan (post 8502), CC BY. Archive object id as given: `SE_SSA_0032_Rotemansarkivet samt SE_SSA_Överståthållarämbetets mantalsuppgifter`; PDF *August Strindberg i Rotemansarkivet 1878-1879*, ledger `H07393` (`SE_SSA_0032-H07393` is only this project's `document_id`). Licence and source details are in [rotemansarkivet.md](rotemansarkivet.md#source-licence-and-attribution). Each figure carries the credit line and its own list of modifications.

| Figure | Shows | Modifications to the scan |
|---|---|---|
| [00_overview](../figures/ledger-07393/00_overview.jpg) | Summary for the README: scan, grid detail, birth-year column detail, the 27 extracted cells | Cropped, scaled; our lines, tint and box drawn on top; cells tiled on white |
| [01_original](../figures/ledger-07393/01_original.jpg) | Left strip of the spread (columns 1–8) | Cropped to the left strip, scaled, JPEG; pixels otherwise unchanged |
| [02_preprocessed](../figures/ledger-07393/02_preprocessed.jpg) | Input to the ruling detector | Grayscale, divided by a morphological background estimate (25 px closing), cropped, scaled |
| [03_detected_lines](../figures/ledger-07393/03_detected_lines.jpg) | Horizontal and vertical ruling masks | Darkened to 35 %, overlaid with our binary masks, cropped, scaled |
| [04_reconstructed_grid](../figures/ledger-07393/04_reconstructed_grid.jpg) | Fitted column lines and row boundaries, measured or interpolated | Cropped, scaled, our lines drawn on top |
| [05_row_boundaries](../figures/ledger-07393/05_row_boundaries.jpg) | Boundaries `B0`–`B27` with labels, columns 2–7 | Cropped to columns 2–7, scaled, our lines and labels drawn on top |
| [06_birth_year_column](../figures/ledger-07393/06_birth_year_column.jpg) | The 27 column-4 cells | Cropped, scaled, our cell polygons tinted at 35 % |
| [07_extracted_cells](../figures/ledger-07393/07_extracted_cells.jpg) | The 27 birth-year crops as extracted | Cropped to our cells, tiled on white, scaled |
| [08_geometric_status](../figures/ledger-07393/08_geometric_status.jpg) | Geometric status per cell | Cropped, scaled, our cell outlines drawn on top |
| [09_coverage_by_page](../figures/ledger-07393/09_coverage_by_page.png) | Cells per folio by geometric status (v2 run), evaluation folios marked | No image content; counts measured by our pipeline |

- "Verified" in figures 8 and 9 means *geometrically self-consistent* only. It is not a held-out accuracy and says nothing about the transcription. Figure 9 includes the evaluation folios, which were inspected after the v1 run, so it describes the v2 run, not held-out performance.
- Layout: title, image and credit are placed in separate bands measured in inches, so a wrapped title cannot overlap the scan (the first committed figure 4 had this defect). Figures 1–8 are 4.5 in wide at 300 dpi, so the text stays legible when the README shows them at half width.
- Figures with SwedPop information (`figures/local/linkage_by_page.png`) and the review sheet stay local.

## Limitations and Next Steps

- **Annotation.** One annotator (the agent), with row-number anchors at ±5 px. A human should spot-check the annotation, and a second annotator would give agreement figures.
- **Confidence.** It measures self-consistency, not correctness. Add a strike-through test before a boundary may snap to a line: rulings span column 3 and the margin, while strikes end in the text and are thicker.
- **Scope.** The pilot covers one ledger, with the columns of the first strip only. Other ledgers may differ in print, scale or pitch; the template offsets and the header rule need re-measuring per print run.
- **Before training on these crops:**
  - a human review of the weak labels with the yes/no sheet;
  - sub-row splitting;
  - fixing strike-through snapping;
  - stratified samples from more ledgers;
  - deduplicating persons who appear in several ledgers (split leakage).
