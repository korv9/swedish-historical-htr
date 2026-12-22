# SwedPop Rotemannen: linkage to the handwritten ledgers (Sprint 1.3)

Method and verified structure of the link between SwedPop Rotemannen records and the scanned ward ledgers (metadata version `2.0, 2026-01-15`; checked 2026-12-22 with [swedpop_explore.py](../../src/swedish_htr/swedpop_explore.py)). **Public version:** it contains no SwedPop values, counts or real record ids, and the identifiers below are synthetic. Measured figures and the record-level evidence are kept locally (`data/swedpop/report/`) pending publication review.

## Answer in Brief

- `ROTEMAN_ID` (table `rotemanid.csv`) is present and unique per row. Every person has at least one.
- It encodes **ledger, page and row**, verified against the data and against a scanned ledger.
- Each row is one archival record: one person on one ledger line. One individual (`ID_I`) usually has several records.
- The ledger number links to `OBSERVATION.LEDGER`, which carries the block, address, ward and parish of each ledger.

## ROTEMAN_ID Structure

The official documentation says only "Unique ID for each record, built from ledger no., page and row" (type VC(20)), with no layout or example. The layout below is **inferred from the data and checked**; it is not documented.

```
character  1-5    6-8   9        10-11   12
           LLLLL  PPP   S        RR      U
           ledger page  suffix   row     sub-row
synthetic  12345  067   0        08      1      (ledger 12345, page 67, row 8, second person)
```

| Part | Evidence (qualitative; counts local) |
|---|---|
| Length and characters | Every id is 12 characters. Nearly all are digits; the rest have one capital letter, always at character 9. |
| Ledger = characters 1–5 | `OBSERVATION.LEDGER` is 12 digits with the constant prefix `3500000`. For almost every record, an observation of the same person has `LEDGER` = `3500000` + this prefix. Two ledger prefixes have no observation. |
| Page = characters 6–8 | The scanned ledger has as many register spreads as its record ids have page numbers, and each spread is headed with its folio number (below). A few records have page `000`. |
| Suffix = character 9 | `0`, or a letter in a minority of ledgers, consistent with inserted pages such as 12A. **Not verified on an image.** |
| Row = characters 10–11 | Almost always `01`–`27`; the printed form has 27 rows per page. Rare anomalies: `00`, `28`, `81`. |
| Sub-row = character 12 | `0` for most records. **Verified on an image:** a printed row with two persons written one above the other has two records, sub-rows `0` and `1`. Their registered birth dates match the two written dates in order. |

Leading zeros matter, so read the CSVs as text:
- `swedpop.connect` uses `all_varchar=true`.
- `swedpop.parse_roteman_id` validates the full pattern and rejects anything else.

## Relational Model (Confirmed Relationships Only)

```mermaid
erDiagram
    PERSON ||--o{ ROTEMANID : "ID_I"
    PERSON ||--o{ OBSERVATION : "ID_I"
    PERSON ||--o{ OCCUPATION : "ID_I"
    PERSON ||--o{ CIVILSTATUS : "ID_I"
    PERSON ||--o{ INCOME : "ID_I"
    PERSON ||--o{ DEATHCAUSE : "ID_I"
    LEDGER ||--o{ ROTEMANID : "ROTEMAN_ID[1:5]"
    LEDGER ||--o{ OBSERVATION : "LEDGER = 3500000 + ledger"
    ROTEMANID ||--o| OCCUPATION : "same ID_I + date"
    ROTEMANID ||--o| CIVILSTATUS : "same ID_I + date"
    PERSON {
        string ID_I PK
        string SEX
        int BIRTH_YEAR "one harmonised value per person"
    }
    ROTEMANID {
        string ROTEMAN_ID PK "ledger+page+suffix+row+subrow"
        string ID_I FK
        int ROTEMAN_YEAR "Assigned date"
    }
    LEDGER {
        string ledger PK "5 digits; not a separate file"
    }
    OBSERVATION {
        string ID_I FK
        int OBSERVATION_NR "not unique per person"
        string LEDGER FK "null on start/end markers"
        string CITY_PROPERTY
        string ADDRESS
    }
```

- **Referential integrity:** every `ID_I` in every table exists in `person`. `ID_D` and `SOURCE` are constant, so `ID_I` alone is a key in this single-database export. Across databases, SwedPop requires `ID_D` + `ID_I`.
- **OCCUPATION and CIVILSTATUS:** every row has the same (`ID_I`, year, month, day) as one of that person's `rotemanid` records. This is a strong *date* link, not a documented foreign key. A few persons have two records on the same date, so for them the link is ambiguous.
- **OBSERVATION:** rows with a `LEDGER` start on the record date of the matching ledger record. `OBSERVATION_NR` is not unique per person, and no natural key was found, so the exact grain is `UNKNOWN`.

## Verification Against the Scanned Ledger (Manual Check)

The scans are Stockholmskällan post 8502, licensed CC BY ([rotemansarkivet.md](rotemansarkivet.md#source-licence-and-attribution)). SwedPop's register fields for ledger `07393` were compared with the scans:

| Item | Scan (CC BY) | SwedPop register | Agreement |
|---|---|---|---|
| Ledger number | Cover stamp `07393` | ledger prefix and `LEDGER` | yes |
| Block, property, address | Kvarteret Pumpstocken, egendomen nr 3, Norrmalmsgatan 6 | `CITY_PROPERTY`, `ADDRESS` | yes |
| Ward and parish | Roten N:r 7, St Jakobs församling | `WARD`, `PARISH_NAME` | yes |
| Period | År 1878–1884 | record years | yes |
| Pages | 15 register spreads | page numbers in the record ids | yes |
| Records on folio 5 | written rows | records with page `005` | yes (same number) |

**PDF page numbers are not original page numbers.**
- PDF page 1 is the cover, and PDF page *k* + 1 shows original folio *k*. This was checked on three folio headers.
- So original page 5 is PDF page 6.

**Candidate reference:**
- Stockholmskällan states that August Strindberg is on page 5, row 19 of this booklet.
- PDF page 6, row 19 reads *Strindberg, Johan August, amanuens vid Kongl. Biblioteket*, born *1849 Jan 22*.
- SwedPop has a record at ledger 07393, page 5, row 19. The field-by-field comparison is individual-level and is kept locally.
- SwedPop holds no names, so the identification rests on the scan and the archive's description.
- The "H" in the archive's `H07393` does not occur in SwedPop.

**Whole-page spot check (folio 5):**
- One reader compared the written birth dates of every row with the registered birth dates of the records on that page.
- After re-reading, all legible years agreed. One day digit is still ambiguous.
- Entries with a year only are stored as `Estimated` (1/1), which is consistent.
- A single page read by one reader is a spot check, not an accuracy estimate.

The single-page PDF (*August Strindbergs mantalsuppgift för år 1870*) predates Rotemannen, whose record years start in 1877. **It cannot be linked.**

## Reconstructing Registered Birth Years per Page

`swedpop.page_table(con, ledger, page)` returns every record of a page in row and sub-row order, with the person's registered birth date and its quality flags. Its output is individual-level and stays local.

Limits:
- **Birth dates are per person, not per record.** A person registered in many ledgers gets the same value on every page, even if a clerk wrote a different year on one of them.
- Some persons have estimated (stored as 1/1) or missing birth dates.
- `ROTEMAN_YEAR/MONTH/DAY` are `Assigned` dates, often `Estimated` or `Interpolated`, not the handwritten entry date.
- **Not every written line has a record.**
  - On the scans, a property owner's line without a birth date has no record, and neither has a struck-through line.
  - A printed row with two persons can have only one record.
  - So a page's records are a subset of its handwritten lines: match row numbers, never count lines.
- Row `00` and page `000` cannot be placed without the image.

## Ground-Truth Levels

| Field | Source | Status |
|---|---|---|
| `source_document_id`, `ledger_id` | ROTEMAN_ID characters 1–5 + `LEDGER` | **1. structured register information** |
| `original_page_number`, `original_row_number` (+ sub-row) | ROTEMAN_ID characters 6–12 | 1 for all records; **2. confirmed archival linkage** only for ledger 07393 (manual check) |
| `field_name`, `reference_value` (birth year) | `person.BIRTH_YEAR` | 1: a **harmonised registered value**, not a transcription of the cell |
| `reference_quality` | `BIRTH_DATE_TYPE`, `BIRTH_ESTIMATION`, `BIRTH_MISSING` | available |
| `image_path`, `bounding_box` | — | not available in Sprint 1.3; **3. confirmed image-to-row alignment** is the Sprint 1.4 pilot |
| `linkage_method`, `linkage_confidence` | ROTEMAN_ID parse + PDF folio header | defined; confidence per ledger needs a check like the one above |
| `validation_status` | — | **4. verified transcription** needs an independent reading of each cell |

**Automatic ground truth is not reliable on its own.** SwedPop gives a strong *weak label* for each row: the expected birth year. Three things are still missing:
- the images;
- a row and cell detector that maps printed rows to image coordinates;
- a check that the written year equals the registered year.
