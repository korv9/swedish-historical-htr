# SwedPop Rotemannen export: data dictionary

Schema of the local Rotemannen export (metadata version `2.0, 2026-01-15`), checked against the official *Documentation SwedPop rectangular files* (CEDAR, version 2026-01-26). Column names and meanings are those documented by SwedPop. **No values or counts from the data appear here**: measured column statistics are kept locally (`data/swedpop/report/`) pending publication review.

All files are UTF-8 with a BOM, `;`-delimited and LF-terminated, with a header row. Read every column as text so codes keep their leading zeros (`swedpop.connect` does this).

The export contains 8 of the 15 documented tables. BIRTH_OCCUPATION, FAMILY, FAMILY_POLLTAX, HOUSEHOLD, MARRIAGE, RELATION, STILLBIRTH and VACCINATION are absent. The documented INCOME columns INCOME_TOTAL, INCOME_SELF_EMPLOYMENT, INCOME_AGRICULTURAL_PROPERTY, INCOME_IMMOVABLE_PROPERTY and INCOME_OTHER_PROPERTY are absent, and so are the PERSON columns BIRTH_RESIDENCE, BAPTISM_*, FUNERAL_*, LEGITIMACY and the other optional variables.

## metadata.csv

Keys: Key `ID`; code list for value meanings.

Columns: `ID`, `ID_D`, `TABLE`, `COLUMN`, `VALUE`, `VERSION`, `EXTRACT`, `ID_D_EXPLANATION`, `EXPLANATION`.

## person.csv

Keys: PK `ID_I` (unique). One harmonised birth and death date per person.

Columns: `ID_D`, `ID_I`, `SOURCE`, `SEX`, `BIRTH_YEAR`, `BIRTH_MONTH`, `BIRTH_DAY`, `BIRTH_DATE_TYPE`, `BIRTH_ESTIMATION`, `BIRTH_MISSING`, `BIRTH_LOCATION`, `BIRTH_LOCATION_NAME`, `DEATH_YEAR`, `DEATH_MONTH`, `DEATH_DAY`, `DEATH_DATE_TYPE`, `DEATH_ESTIMATION`, `DEATH_MISSING`, `DEATH_LOCATION`, `DEATH_LOCATION_NAME`.

## rotemanid.csv

Keys: PK `ROTEMAN_ID` (unique; structure in [swedpop-archival-linkage.md](swedpop-archival-linkage.md)); FK `ID_I` → person. One row per archival record.

Columns: `ID_D`, `ID_I`, `SOURCE`, `ROTEMAN_ID`, `ROTEMAN_YEAR`, `ROTEMAN_MONTH`, `ROTEMAN_DAY`, `ROTEMAN_DATE_TYPE`, `ROTEMAN_ESTIMATION`, `ROTEMAN_MISSING`.

## observation.csv

Keys: No single-column or `(ID_I, OBSERVATION_NR)` key; no exact duplicate rows. FK `ID_I` → person; `LEDGER` = `3500000` + ROTEMAN_ID ledger. Rows without `LEDGER` are start/end markers.

Columns: `ID_D`, `ID_I`, `SOURCE`, `OBSERVATION_NR`, `LEDGER`, `CITY_PROPERTY`, `ADDRESS`, `WARD`, `RESIDENCE_NAME`, `URBAN_RURAL`, `LOCALITY`, `LOCALITY_NAME`, `PARISH`, `PARISH_NAME`, `COUNTY`, `COUNTY_NAME`, `END_OBSERVATION`, `START_OBSERVATION`, `ARRIVAL_FROM`, `ARRIVAL_FROM_NAME`, `DEPARTURE_TO`, `DEPARTURE_TO_NAME`, `START_YEAR`, `START_MONTH`, `START_DAY`, `START_DATE_TYPE`, `START_ESTIMATION`, `START_MISSING`, `END_YEAR`, `END_MONTH`, `END_DAY`, `END_DATE_TYPE`, `END_ESTIMATION`, `END_MISSING`.

## occupation.csv

Keys: FK `ID_I` → person; `(ID_I, OCCUPATION_YEAR, _MONTH, _DAY)` always equals a rotemanid record date of the same person.

Columns: `ID_D`, `ID_I`, `SOURCE`, `OCCUPATION_NR`, `OCCUPATION_HISCO`, `OCCUPATION_HISCO_RELATION`, `OCCUPATION_HISCO_STATUS`, `OCCUPATION_HISCO_PRODUCT`, `OCCUPATION_STANDARD`, `OCCUPATION_YEAR`, `OCCUPATION_MONTH`, `OCCUPATION_DAY`, `OCCUPATION_DATE_TYPE`, `OCCUPATION_ESTIMATION`, `OCCUPATION_MISSING`.

## civilstatus.csv

Keys: Key `(ID_I, CIVIL_NR)`; every row's `(ID_I, date)` equals a rotemanid record date.

Columns: `ID_D`, `ID_I`, `SOURCE`, `CIVIL_NR`, `CIVIL_STATUS`, `CIVIL_YEAR`, `CIVIL_MONTH`, `CIVIL_DAY`, `CIVIL_DATE_TYPE`, `CIVIL_ESTIMATION`, `CIVIL_MISSING`.

## income.csv

Keys: Key `(ID_I, INCOME_YEAR)`; two tax years only.

Columns: `ID_D`, `ID_I`, `SOURCE`, `INCOME_CAPITAL`, `INCOME_LABOUR`, `INCOME_TAXED`, `POVERTY_STATUS`, `RENT`, `INCOME_YEAR`, `INCOME_MONTH`, `INCOME_DAY`, `INCOME_DATE_TYPE`, `INCOME_ESTIMATION`, `INCOME_MISSING`.

## deathcause.csv

Keys: Key `(ID_I, DEATH_CAUSE_NR)`.

Columns: `ID_D`, `ID_I`, `SOURCE`, `DEATH_CAUSE_NR`, `DEATH_CAUSE_ICD10H`, `DEATH_CAUSE_STANDARD`.

## Coded values (from `metadata.csv` and the documentation; qualitative checks on the data)

- `ID_D` = `Rotemannen` and `SOURCE` = `Ward ledgers` in every row of every data table.
- `*_DATE_TYPE`: `Assigned` for all ROTEMAN, OBSERVATION, OCCUPATION and CIVIL dates; `Reported` or `Event` for BIRTH.
- `*_ESTIMATION`: `Exact`, `Estimated`, `Interpolated`. Metadata lists `Interpolation`: a spelling mismatch. Estimated birth dates are stored with month and day 1/1.
- `*_MISSING`: `Unavailable`. `DEATH_MISSING` is set for everyone without a death date, which is not evidence of survival: Rotemannen ends in 1926.
- `OCCUPATION_HISCO`: 5-digit HISCO codes; also 4-digit values (consistent with a dropped leading zero), `-1` (titles without an occupation) and `-2` (undocumented, meaning `UNKNOWN`).
- `WARD`: mixed formatting of the same ward (`2` and `02`); normalise before grouping.
- `SEX`: `Female`, `Male`, `Unknown` (`Hermaphrodite` is defined in metadata but unused).
