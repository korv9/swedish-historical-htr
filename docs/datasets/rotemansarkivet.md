# Rotemansarkivet sample pages: layout findings (Sprint 1.2)

Read-only inspection of two owner-supplied PDFs, made on 2026-12-22. No extraction pipeline exists yet. The PDFs live in gitignored `data/raw/rotemansarkivet/` and are never committed. Page renders used for this inspection stayed outside the repository.

## Files

| File | Pages | Content | Raster |
|---|---:|---|---|
| `rotemansarkivet-78-79.pdf` (8,488,507 B) | 16 | Page 1: cover of a *Mantalsbok för Stockholms stad*, Roten 7, kvarteret Pumpstocken, St Jakobs församling, Norrmalmsgatan 6, covering 1878–1884. Pages 2–16: register spreads. | One JPEG per page, no text layer. Cover 1183×1475 px; spreads about 3,460–3,550 × 1,465–1,482 px |
| `rotemansarkivet-78-79-en-sida.pdf` (784,084 B) | 1 | A handwritten *Uppgift till Mantals- och Skatteskrivning* (return for the 1870 census and tax registration, dated 1869). Free layout with a small hand-ruled birth-date box. | One CMYK JPEG, 2261×3794 px, no text layer |

The register spreads are about 100 dpi. Measured in Sprint 1.4 ([ledger-07393-table-extraction.md](ledger-07393-table-extraction.md)): row pitch 45–46 px (row 1 about 58 px), and the birth-year column is about 48 px wide, so a birth-year cell is about 48×46 px. That is small for single digits; ARDIS images have a median of 250×116 px. (The Sprint 1.2 estimate of about 100 px per row was wrong.)

## Source, licence and attribution

`[USER]` 2026-12-22 reviewed the source page; facts below as stated there (read 2026-12-22).

- **Source:** Stockholmskällan, post 8502, *August Strindberg i Stockholms folkbokföring under 1870-talet*, <https://stockholmskallan.stockholm.se/post/8502>. Three PDFs; two are used here:
  - `rotemansarkivet-78-79.pdf` = *August Strindberg i Rotemansarkivet 1878-1879* (the download URL contains `H07393`; the cover stamp reads `07393`).
  - `rotemansarkivet-78-79-en-sida.pdf` = *August Strindbergs mantalsuppgift för år 1870*.
- **Archive:** Stockholms stadsarkiv. Object id as given: `SE_SSA_0032_Rotemansarkivet samt SE_SSA_Överståthållarämbetets mantalsuppgifter`. Creator field: Strindberg, August (1849–1912). Period 1869–1879.
- **Licence:** CC BY ("Du får använda materialet fritt om du anger upphov"). The page gives no exact credit line. Use: *Source: Stockholms stadsarkiv, Rotemansarkivet, via Stockholmskällan (post 8502), CC BY.*
- **Modifications:** none in this document. Any rendered page, crop, threshold or overlay derived from these scans must state the change next to the image. The Sprint 1.4 figures list theirs in [ledger-07393-table-extraction.md](ledger-07393-table-extraction.md#phase-7-visualisations).
- The PDFs stay out of Git (owner copies in `data/raw/`); derived figures may be published with the credit line above.

## Register layout (pages 2–16)

- **A printed form, identical on every spread.**
  - 41 numbered columns. The left page holds columns 1–21: name and occupation, nationality, nobility, birth year/month/day, birth folio, birth parish and county, marital status, vaccination, schooling. The right page holds columns 22–41: church registration parish, poor relief, moved-in date and origin, notes, moved-out date and destination, death year and folio.
  - 27 printed rows per page, with the row numbers printed in the left margin, the gutter and the right margin.
  - The header holds the block (*kvarter*) number and the street address.
- **The spreads are stitched from overlapping scans.** The running title is cut and duplicated at the seams ("Mantalsbok f|ockholms stad"), and the halves are offset vertically by a few pixels. A ruled row is therefore not one straight line across the spread.
- **Handwriting does not respect the rows.**
  - Two persons can share one printed row (page 2, row 5).
  - Entries sit between rulings, and descenders cross into the next row.
  - Ditto marks (`"`, `d:o`, `do`) and braces spanning rows stand for repeated values.
- **Overlays:**
  - Many entries are struck through, which marks people who moved out or died.
  - Red pencil draws vertical strokes over whole households, and individual years are crossed out in red.
  - Ink colours: black, blue and red check marks, plus faint stamps.
  - The paper is yellowed, and pages carry stains and gutter shadows.

## Date formats observed

| Field (column) | Example strings | Form |
|---|---|---|
| Birth year, month and day (4–6) | `1851 Dec 6`, `1850 Okt 28`, `1827 Juni 27`, `1796 April 4` | 4-digit year in its own cell; month as a Swedish abbreviation or word; day as 1–2 digits |
| Moved in / moved out (29, 35) | `1878`, `79 27/5`, `82 16/11`, `80 11/10` | Usually a **2-digit year with day/month written as a superscript fraction**, sometimes a full 4-digit year, ditto marks inside blocks |
| Death (40) | `82 29/6` | Same as moved |
| Form date (single page) | `18 November 1869`, `för år 1870`, `1849 Jan 22` | Running text and a small table |

**Birth years on the two spreads read (pages 2 and 9):**
- They span **1796–1883**, mostly the 1820s–1870s.
- ARDIS covers 1891–1978 only. In ARDIS the second digit is always 8 or 9, and when it is 8 the third digit is always 9 ([ardis.md](ardis.md)).
- So a four-head model trained on ARDIS has **never seen a `7` in position 2 or anything but `9` after `18`**.
- Its digit heads cannot be expected to produce 17xx or 1800–1889 years, which are nearly all the Rotemansarkivet birth years. The model also does not read 2-digit or fraction dates.
- Measured ARDIS results therefore do not transfer to this material. Any use here needs new training data from it, or synthetic data covering the missing digit combinations.

## Classical computer-vision approach to rows and cells (assessment, not implemented)

The fixed printed form makes a template-registration approach realistic. These are candidate steps and their risks:

1. **Split the stitched spread** into its scan halves, located by the duplicated header and the page gutter. Register each half separately.
2. **Binarize and separate the inks.**
   - Grayscale with background flattening (a large median or morphological closing), then a local threshold (Sauvola).
   - Masks by colour (HSV) separate red pencil and blue check marks from black ink and printed ruling.
3. **Detect the printed ruling.**
   - Morphological opening with long horizontal and vertical kernels, then the Hough transform or projection profiles.
   - Vertical column rules are long and strong. Row rules are faint.
   - Handwritten strike-throughs are also long horizontal strokes. Tell them apart by the expected periodic row spacing (27 rows), by stroke width and colour, and by the fact that strike-throughs end inside the name column.
4. **Fit the template.** Column x-positions are fixed fractions of the form; the 41 printed column numbers and the printed row numbers act as anchors. Fit a homography or piecewise-affine transform per half page. This tolerates warping better than taking each detected line literally.
5. **Assign handwriting to cells.**
   - Take connected components of the handwriting mask, assign each to a column by its x-span and to a row by the centroid against the fitted grid, and crop with a margin into the next row.
   - Two persons in one row and multi-row braces need component clustering rather than fixed cell crops.
6. **Extract dates first.** Birth-year cells (column 4) are narrow, isolated and give 4-digit years: the closest analogue to ARDIS and the cheapest first target. Moved and death dates need a different model for 2-digit years with fractions.

**Tools:** OpenCV or scikit-image would be needed; neither is a dependency yet. Add one only when the extraction sprint is approved.

**Evaluation:** start by hand-labelling a few spreads, recording row and cell boxes plus transcriptions of the year cells, and measure detection precision and recall before any recognition.
