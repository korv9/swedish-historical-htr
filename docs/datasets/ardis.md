# ARDIS date strings

Authoritative description of the ARDIS date-string data as this repository ingests it. Measurements were taken on 2026-12-22, locally (Windows 10, Python 3.12.5, uv 0.13.0), at repository state Sprint 1.1 (uncommitted on `41b3513`). Regenerate them with the commands below; [Sprint 1.1](../sprints/htr/1.1-ardis-acquisition-exploration.md) records how they were verified.

## Source and licence

| Item | Value |
|---|---|
| Repository | <https://github.com/ardisdataset/ARDIS>, branch `Updates-Date-String` (identical archives on `master`) |
| Pinned commit | `71dc5acbc7a59309b262864a8aacfa3aee6649c9` (2024-09-09; date-string archives last changed 2020-04-04) |
| Archives | `Date Strings Part I.zip` (18,962,345 B), `Part II.zip` (16,503,997 B), `Part III.zip` (6,196,829 B) |
| Integrity | Size + Git blob SHA-1 from the GitHub contents API, checked on every run; SHA-256 recorded in `ingest_report.json` |
| Origin | Year strings cropped automatically from Swedish church records (Arkiv Digital), 19th–20th century |
| Citation | Kusetogullari, Yavariabdi, Cheddad, Grahn, Hall, "ARDIS: A Swedish Historical Handwritten Digit Dataset", *Neural Computing and Applications*, 2019. DOI [10.1007/s00521-019-04163-3](https://doi.org/10.1007/s00521-019-04163-3) |

**Terms of use** (from the official dataset page): research use only; **no redistribution**; publications must credit the authors above. The GitHub repository has no licence file.

Consequences for this repository:
- Archives, extracted images and the per-image manifest stay out of Git (`data/` is ignored).
- The `explore-ardis` workflow uploads only aggregate outputs (counts, plots, quality report) by default. Image sample grids and `manifest.csv` are uploaded only when `upload_dataset_derivatives` is set, with 3-day retention. Artifacts of a public repository are downloadable by any signed-in GitHub user, so treat that option as sharing the data.
- Images shown in docs or papers need the citation and should stay limited to a few illustrative examples.

## Running

```sh
uv run python -m swedish_htr.ardis --root data/ardis          # download, verify, extract, manifest
uv run python -m swedish_htr.ardis_explore --root data/ardis  # report, plots, sample grids
```

Remote: run the manual workflow `.github/workflows/explore-ardis.yml` (`workflow_dispatch`, ubuntu-latest, CPU only, no secrets). Disk use is about 100 MB (40 MB archives, 60 MB extracted).

Layout under `--root`: `raw/` (archives), `extracted/Part {I,II,III}/` (images + original `.xlsx`), `manifest.csv`, `ingest_report.json`, `report/` (`report.md`, `stats.json`, `near_duplicate_conflicts.json`, `plots/`, `samples/`). Image ids appear only in `manifest.csv`, `near_duplicate_conflicts.json`, `samples/` and, when a check fails, `ingest_report.json`. CI uploads these only on request. The default `ardis-report` artifact holds `ingest.log`, `report.md`, `stats.json` and `plots/`; a test asserts that no fixture image id reaches `stats.json` or `report.md`.

Re-running is idempotent: verified archives are not downloaded again, extraction is skipped when its marker names the same archive SHA-1, and `manifest.csv` and `ingest_report.json` came out byte-identical across two runs on the real data.

## Metadata schemas (as found)

| Part | Sheet | Columns | Rows |
|---|---|---|---:|
| I | `Sheet1` | `Image_Left`, `Image_Right`, `City`, `Date`, `Category` | 2,548 |
| II | `Sheet1` | `Image_Left`, `Image_Right`, `City`, `Date`, `Category` | 3,296 |
| III | `Sheet1` | `Image_name`, `City`, `Date`, `Category`, *(unnamed)* | 1,520 |

- `Date` is an integer year in every part. In this data the label of an image is the year, a four-digit string.
- `Category` is the church-record type: `Vigda` (marriages), `Döda` (deaths), `Födda` (births), `Inflyttade, utflyttade` / `Inflyttade` (migration), and `K` (84 images, Part III, meaning undocumented).
- Part III's unnamed fifth column holds `Forts.` ("continued") in 12 rows and is kept as `note`.
- **Part II text is mojibake**: UTF-8 bytes stored as ISO-8859-2 characters (`DĂśda` for `Döda`) inside the `.xlsx` itself. Re-encoding as ISO-8859-2 and decoding as UTF-8 repairs all 39 affected distinct values to valid Swedish parish names and categories. The manifest keeps both the repaired value and the original (`city_raw`, `category_raw`).

## Image-to-label mapping

**Rule:** each metadata row is one record. Every non-empty image cell (`Image_Left`, `Image_Right`, or `Image_name`) names one image file `<cell>.jpg` in the same part's folder. That image's label is the row's `Date`.

Evidence that the rule holds:

| Check | Part I | Part II | Part III |
|---|---:|---:|---:|
| Images in archive (official page: 3,977 / 4,503 / 1,520) | 3,977 | 4,503 | 1,520 |
| Image references in metadata | 3,977 | 4,503 | 1,520 |
| References without an image file (exact name match) | 0 | 0 | 0 |
| Images without a reference | 0 | 0 | 0 |
| Duplicate references | 0 | 0 | 0 |
| Rows with both Left and Right | 1,429 | 1,207 | — |

- **Naming:** Part I right images carry a `T_` prefix (synthetic example: `T_v123456.b0010.s001`). In Part II, 3,252 of the 3,296 left images carry `DateLocated_`, and right images have no prefix. When both are present, the two names share the same stem in all 2,636 records. The stem `v<volume>[letter].b<image>[.s<page>]` is an Arkiv Digital reference. The manifest's `volume` field is parsed from it for all 10,000 images.
- **What Left/Right means:** I inspected 25 records by eye (5 during investigation, 20 in `left_right_pairs.png`). Left and Right are two separately handwritten copies of the same year from the left and right pages of one spread. Both show the row's year in every inspected case. They are different images by the same writer, not duplicates.
- **Independent check against the official Readme** (`Readme.pdf`, 2019-03-29, per-part image-level `[min max mean mode std]`):

  | Part | Official | Measured on the pinned archives |
  |---|---|---|
  | I | 1895 1964 1908.784 1903 11.157 | 1895 1964 1908.776 1902/1903 (tie) 11.1503 |
  | II | 1891 1919 1906.2496 1901 7.1322 | identical |
  | III | 1895 1978 1908.0316 1902 11.4192 | identical |

  The Part I difference is fully explained. The 2019 Part I archive (`bc450e40`) reproduces the official numbers exactly. The 2020-04-04 update changed exactly one Part I label. The image shows the new value, so the update is a correction (identifier kept locally in `data/ardis/public-redactions.md`).

## Measured characteristics

All figures are image-level over all 10,000 images unless stated otherwise. Full numbers are in `report/stats.json`.

| Characteristic | Value |
|---|---|
| Images / unique (SHA-256) | 10,000 / 10,000 |
| Records / records with two images | 7,364 / 2,636 |
| Source volumes | 351 (150 / 117 / 89 per part). Median 20 images per volume, max 202 |
| Parishes (`City`) | 147. Parts I and III share 14 northern parishes. Part II (southern Sweden, e.g. Växjö, Ljungby, Södertälje) shares none with either |
| Year range | 1891–1978, 87 distinct years |
| Decades | 1890s 1,988 · 1900s 4,363 · 1910s 2,930 · 1920s 446 · 1930s 150 · 1940s 60 · 1950s 40 · 1960s 14 · 1970s 9 |
| Imbalance | Largest class 1901 (510 images, 5.1%). Smallest class 1 image. 39 of 87 years have fewer than 10 images. Effective number of classes 33.2 |
| Digits by position | 1st always `1`. 2nd `9` 8,012 / `8` 1,988. 3rd mostly `0`/`1`/`9`. 4th roughly uniform (897–1,107 per digit) |
| Categories | Vigda 3,745 · Döda 3,293 · Födda 2,826 · K 84 · Inflyttade, utflyttade 41 · Inflyttade 11 |
| Format | JPEG, RGB (3 channels) for all images. Sizes not normalized |
| Width px | 65–359, median 250 (p5 135, p95 285) |
| Height px | 27–230, median 116 (p5 84, p95 142) |
| Aspect ratio w/h | 0.61–4.38, median 2.06. Extremes are tight or tiny crops, which are still legible |
| Missing labels / malformed years / corrupt images | 0 / 0 / 0. Every image decodes fully with Pillow |
| Exact duplicates | 0 |
| Near duplicates (dHash ≤ 4 of 64 bits) | 2 pairs, both with different labels. On inspection both are distinct images with correct labels (dHash false positives) |
| Records with conflicting labels | 0 (by construction: one year per row) |

## Data quality issues

1. **Label noise exists.** A visual audit of 104 images gave 103 correct and 1 wrong. The audit covered seed-0 random grids of 24 per part, 20 left/right images, and one image for each of the 12 rarest years. The wrong one is a Part III image whose label differs from the written year; the identifier and labels are kept locally in `data/ardis/suspected-label-errors.csv`, because the ARDIS licence forbids redistribution. A rough rate of about 1% is consistent with this, but the sample is too small to estimate it.
2. **Part II metadata text is mojibake.** It is repaired, and the raw value is kept.
3. **Part III is visually different.** Many of its images have a pre-printed leading `1`, with the rest handwritten. A model can learn the part as a shortcut.
4. **The undocumented category `K`** has 84 images in Part III.
5. **The rare years are concentrated.** Years 1940–1978 have 123 images from only 5 volumes, and 3 of those volumes hold 88% of them.

## Leakage risks

- **Same writer and same record.** Left/right pairs are the same year written by the same hand. Volumes hold a median of 20 images over a median of 13 distinct years, by one or a few writers. A random image-level split puts the same handwriting, and often the same year by the same hand, in both train and test, which inflates accuracy.
- **Volumes across parts.** 5 volumes (`v122372`, `v122529`, `v137602`, `v138669`, `v138991`) appear in both Part I and Part III with different images. Splitting by part therefore does not separate writers completely.
- **Recommended split unit:** the volume. Records never span volumes (0 cases), so a volume-grouped split also keeps every left/right pair together.

## Manifest (`manifest.csv`)

One row per image, sorted by part and image id. Columns: `image_id`, `path` (relative to root), `part`, `record_id` (`<part>-<xlsx row>`), `side` (`left`/`right`/`single`), `year`, `city`, `category`, `note`, `volume`, `source_xlsx`, `source_row`, `source_column`, `city_raw`, `category_raw`, `sha256`, `bytes`, `width`, `height`, `mode`, `format`.
