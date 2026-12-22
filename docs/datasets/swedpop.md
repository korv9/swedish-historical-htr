# SwedPop Rotemannen export (Sprint 1.3)

The owner ordered a rectangular export from the SwedPop portal: database **Rotemannen**, the digitised Stockholm *rotemansarkivet* population registers. It covers all individuals, without cohort filters. The declared purpose is exploratory analysis and the possible external validation of HTR models on historical Swedish records.

**Public version.** This page describes the methodology, tooling and qualitative findings. Measured statistics, plots and ledger rankings are kept locally in `data/swedpop/report/` until the owner's publication review is complete.

- Schema: [swedpop-data-dictionary.md](swedpop-data-dictionary.md)
- Linkage to the scanned ledgers: [swedpop-archival-linkage.md](swedpop-archival-linkage.md)

## Governance

- **Terms** (SwedPop terms and conditions, reviewed by the owner 2026-12-22):
  - Do not distribute the data, or any part of it, to third parties.
  - No commercial use.
  - Use the data only for the purpose stated in the order.
  - Publications must cite SwedPop as the data provider and the Demographic Database (DDB), Umeå University, as the repository holder. Citation used by this project (from the official [DOI landing page](https://swedpop.se/doi-for-swedpop-4-0/), checked 2026-12-22):
    > SwedPop. (2026). *Version 4 of Harmonised Data in SwedPop.* (Version 4). [Dataset]. Demographic Data Base (DDB), Umeå University. <https://doi.org/10.48524/SWEDPOP-V4-0>
  - Component versions are separate. The landing page lists the Rotemannen database as version 2.0 (2025-11-20) within SwedPop harmonised data (IDS) version 4.0. The owner verified this mapping against the official version documentation.
  - The export's own metadata gives `2.0, 2026-01-15` for the Rotemannen rectangular data. The version number agrees with Rotemannen 2.0. The same field gives `2.0` for SDB and SEDD as well, which the landing page lists as database version 3.0, so the field is read as the release of the rectangular files, not of each database.
- **Local only:**
  - Raw files, code lists, individual-level records and anything derived from them, including page tables and aligned cells.
  - All of it lives under the gitignored `data/` folder: `data/raw/` and `data/raw/swedpop-codelists/`.
  - No workflow reads it, and it is never sent to external services.
- **Pending publication review:**
  - The aggregate reports in `data/swedpop/report/`.
  - The full measured versions of these documents, in `data/swedpop/report/findings/`.
- **Synthetic examples only** in tests and public docs ([tests/test_swedpop.py](../../tests/test_swedpop.py)).

## Files Received

- **Data files.** Eight uncompressed CSV files:
  - `person`, `rotemanid`, `observation`, `occupation`, `civilstatus`, `income`, `deathcause` and `metadata`.
  - All are UTF-8 with a BOM, `;`-delimited, with LF line endings and a header row.
- **Documentation.** The official *Documentation SwedPop rectangular files* (CEDAR, Umeå University, version 2026-01-26).
- **Code lists.** Separate code-list files for occupations, causes of death, parishes and countries.

| | |
|---|---|
| Contents compared with the documentation | 8 of the 15 documented tables; some documented columns are absent ([data dictionary](swedpop-data-dictionary.md)) |
| Size | about 6.4 GB; `observation.csv` is the largest |
| Tool | DuckDB queries the CSVs in place, without copies or conversions. A full profile takes a few minutes on a laptop |

```sh
uv run python -m swedish_htr.swedpop --raw data/raw            # inventory (headers, sizes)
uv run python -m swedish_htr.swedpop_explore --raw data/raw    # stats.json, report.md, plots/ in data/swedpop/report
```

## Method

[swedpop_explore.py](../../src/swedish_htr/swedpop_explore.py) writes aggregates only. Its stages:

1. **Profile.** Row counts, the share of non-null values and the number of distinct values for every column, plus key candidates.
2. **Linkage.**
   - Parses `ROTEMAN_ID`.
   - Joins its ledger to `OBSERVATION.LEDGER`.
   - Measures page and row distributions, sub-rows, page suffixes, anomalies and repeated persons within a ledger.
   - Matches the dates of occupation and civil-status rows to record dates.
3. **Quality checks.**
   - Orphans and duplicates.
   - Impossible calendar dates.
   - Death before birth, and birth after the record.
   - Extreme ages.
   - Observations whose start is after their end.
   - Mixed code formats.
4. **Distributions.** Years, sex, age at record, birthplaces, start and end reasons, HISCO major groups by decade, income years and poverty status, and causes of death.
5. **ARDIS compatibility.**
   - Compares registered birth years per record with the ARDIS label manifest: same years, coverage by frequency, and the digit distribution per position.
   - Counts digit pairs that never occur in ARDIS.
6. **Ledger ranking.**
   - Ranks ledgers by number of records × share of birth years in the target range × share of exact birth dates.
   - Excludes ledgers with row anomalies.
   - Ranks separately for in-distribution years (ARDIS 1891–1978) and out-of-distribution years (before 1891).

## Qualitative Findings

- **Integrity:**
  - Referential integrity holds: no orphan `ID_I`.
  - Every person has at least one archival record.
  - `ROTEMAN_ID` is unique and always parses.
- **Defects to flag, not drop:**
  - Rare impossible calendar birth dates, mostly 29 February in non-leap years.
  - A few observations whose start is after their end.
  - Mixed `WARD` formatting.
  - An undocumented HISCO code `-2`.
  - The label `Interpolated` in the data versus `Interpolation` in the metadata.
- **Legitimate historical patterns:**
  - Most death dates are absent. Deaths after 1926, or outside Stockholm, are not observed.
  - The same person appears repeatedly within one ledger, which is consistent with re-registration.
  - Record dates are administrator-assigned, and often estimated or interpolated.
- **Selection:** only people registered in Stockholm's ward ledgers are covered. In-movers enter at arrival and are lost when they leave.
- **ARDIS compatibility:**
  - Most records are born before 1891, which is outside ARDIS coverage.
  - At digit position 2, SwedPop is dominated by `8`, while ARDIS is dominated by `9`.
  - Many SwedPop records have digit combinations that ARDIS never contains.
  - A minority of records fall in well-covered ARDIS years, which makes an in-distribution evaluation possible. The out-of-distribution part tests the failure mode documented in Sprint 1.2 (0 % accuracy on unseen years).
- **Birth years are one harmonised value per person**, not a per-record transcription, so disagreements between ledgers cannot be seen ([linkage](swedpop-archival-linkage.md#reconstructing-registered-birth-years-per-page)).

## Ledgers to Acquire Next

- The local report lists the top-ranked ledgers for three purposes:
  - an in-distribution set: births mostly 1891 or later, in ledgers from about 1902–1926;
  - an out-of-distribution set: births almost all before 1891, including another ledger of the same parish and ward as 07393;
  - mixed ledgers covering both regimes.
- Ledger ids are archive references. The owner can request these volumes from Stockholms stadsarkiv.
- The ledger we hold, 07393, is entirely out of distribution.

## Limitations

- Registered values are not transcriptions.
- Not every handwritten line has a record.
- Images exist for one ledger only (CC BY, [rotemansarkivet.md](rotemansarkivet.md#source-licence-and-attribution)).
- Not documented: the observation grain, HISCO `-2`, the page-suffix letters and row `00`.
