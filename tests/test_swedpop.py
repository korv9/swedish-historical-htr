"""SwedPop module on a synthetic export (real column headers, fabricated values only)."""

import json
from pathlib import Path

import pytest

from swedish_htr import swedpop, swedpop_explore

HEADERS = {
    "metadata": "ID;ID_D;TABLE;COLUMN;VALUE;VERSION;EXTRACT;ID_D_EXPLANATION;EXPLANATION",
    "person": "ID_D;ID_I;SOURCE;SEX;BIRTH_YEAR;BIRTH_MONTH;BIRTH_DAY;BIRTH_DATE_TYPE;"
    "BIRTH_ESTIMATION;BIRTH_MISSING;BIRTH_LOCATION;BIRTH_LOCATION_NAME;DEATH_YEAR;DEATH_MONTH;"
    "DEATH_DAY;DEATH_DATE_TYPE;DEATH_ESTIMATION;DEATH_MISSING;DEATH_LOCATION;DEATH_LOCATION_NAME",
    "rotemanid": "ID_D;ID_I;SOURCE;ROTEMAN_ID;ROTEMAN_YEAR;ROTEMAN_MONTH;ROTEMAN_DAY;"
    "ROTEMAN_DATE_TYPE;ROTEMAN_ESTIMATION;ROTEMAN_MISSING",
    "observation": "ID_D;ID_I;SOURCE;OBSERVATION_NR;LEDGER;CITY_PROPERTY;ADDRESS;WARD;"
    "RESIDENCE_NAME;URBAN_RURAL;LOCALITY;LOCALITY_NAME;PARISH;PARISH_NAME;COUNTY;COUNTY_NAME;"
    "END_OBSERVATION;START_OBSERVATION;ARRIVAL_FROM;ARRIVAL_FROM_NAME;DEPARTURE_TO;"
    "DEPARTURE_TO_NAME;START_YEAR;START_MONTH;START_DAY;START_DATE_TYPE;START_ESTIMATION;"
    "START_MISSING;END_YEAR;END_MONTH;END_DAY;END_DATE_TYPE;END_ESTIMATION;END_MISSING",
    "occupation": "ID_D;ID_I;SOURCE;OCCUPATION_NR;OCCUPATION_HISCO;OCCUPATION_HISCO_RELATION;"
    "OCCUPATION_HISCO_STATUS;OCCUPATION_HISCO_PRODUCT;OCCUPATION_STANDARD;OCCUPATION_YEAR;"
    "OCCUPATION_MONTH;OCCUPATION_DAY;OCCUPATION_DATE_TYPE;OCCUPATION_ESTIMATION;OCCUPATION_MISSING",
    "civilstatus": "ID_D;ID_I;SOURCE;CIVIL_NR;CIVIL_STATUS;CIVIL_YEAR;CIVIL_MONTH;CIVIL_DAY;"
    "CIVIL_DATE_TYPE;CIVIL_ESTIMATION;CIVIL_MISSING",
    "income": "ID_D;ID_I;SOURCE;INCOME_CAPITAL;INCOME_LABOUR;INCOME_TAXED;POVERTY_STATUS;RENT;"
    "INCOME_YEAR;INCOME_MONTH;INCOME_DAY;INCOME_DATE_TYPE;INCOME_ESTIMATION;INCOME_MISSING",
    "deathcause": "ID_D;ID_I;SOURCE;DEATH_CAUSE_NR;DEATH_CAUSE_ICD10H;DEATH_CAUSE_STANDARD",
}


def row(table: str, **values: str) -> str:
    cols = HEADERS[table].split(";")
    return ";".join(values.get(c, "") for c in cols)


def make_export(raw: Path) -> None:
    """Two people. Person 1: records on ledger 00012 page 3 rows 1 and 1 (sub-row 1)."""
    raw.mkdir(parents=True)
    people = [
        row("person", ID_D="Rotemannen", ID_I="1", SOURCE="Ward ledgers", SEX="Male",
            BIRTH_YEAR="1850", BIRTH_MONTH="1", BIRTH_DAY="1", BIRTH_DATE_TYPE="Reported",
            BIRTH_ESTIMATION="Estimated", BIRTH_LOCATION="1", BIRTH_LOCATION_NAME="X"),
        row("person", ID_D="Rotemannen", ID_I="2", SOURCE="Ward ledgers", SEX="Female",
            BIRTH_YEAR="1895", BIRTH_MONTH="2", BIRTH_DAY="29", BIRTH_DATE_TYPE="Event",
            BIRTH_ESTIMATION="Exact", BIRTH_LOCATION="2", BIRTH_LOCATION_NAME="Y",
            DEATH_YEAR="1920", DEATH_MONTH="5", DEATH_DAY="1"),
    ]  # fmt: skip
    rec = [
        ("1", "000120030010", "1880"),
        ("1", "00012003A011", "1881"),
        ("2", "000130010270", "1900"),
    ]
    rotemanid = [
        row("rotemanid", ID_D="Rotemannen", ID_I=i, SOURCE="Ward ledgers", ROTEMAN_ID=r,
            ROTEMAN_YEAR=y, ROTEMAN_MONTH="1", ROTEMAN_DAY="1", ROTEMAN_DATE_TYPE="Assigned",
            ROTEMAN_ESTIMATION="Exact")
        for i, r, y in rec
    ]  # fmt: skip
    obs = [
        row("observation", ID_D="Rotemannen", ID_I=i, SOURCE="Ward ledgers", OBSERVATION_NR="1",
            LEDGER="3500000" + r[:5], WARD="1", PARISH_NAME="P", START_OBSERVATION="Unknown",
            END_OBSERVATION="Unknown", START_YEAR=y, START_MONTH="1", START_DAY="1", END_YEAR=y)
        for i, r, y in rec
    ]  # fmt: skip
    occ = [
        row("occupation", ID_D="Rotemannen", ID_I="1", SOURCE="Ward ledgers", OCCUPATION_NR="1",
            OCCUPATION_HISCO="-1", OCCUPATION_YEAR="1880", OCCUPATION_MONTH="1", OCCUPATION_DAY="1")
    ]  # fmt: skip
    tables = {
        "metadata": [
            row("metadata", ID="1", ID_D="SWEDPOP", TABLE="PERSON", COLUMN="SEX", VALUE="Male")
        ],
        "person": people,
        "rotemanid": rotemanid,
        "observation": obs,
        "occupation": occ,
        "civilstatus": [row("civilstatus", ID_D="Rotemannen", ID_I="2", SOURCE="Ward ledgers",
                            CIVIL_NR="1", CIVIL_STATUS="Married", CIVIL_YEAR="1900")],
        "income": [row("income", ID_D="Rotemannen", ID_I="2", SOURCE="Ward ledgers",
                       POVERTY_STATUS="Not poor", INCOME_YEAR="1890")],
        "deathcause": [row("deathcause", ID_D="Rotemannen", ID_I="2", SOURCE="Ward ledgers",
                           DEATH_CAUSE_NR="1", DEATH_CAUSE_ICD10H="A01")],
    }  # fmt: skip
    for t, lines in tables.items():
        text = "\n".join([HEADERS[t], *lines]) + "\n"
        (raw / f"{t}.csv").write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))


def test_parse_roteman_id_layout():
    r = swedpop.parse_roteman_id("123450670081")  # synthetic
    assert (r.ledger, r.page, r.page_suffix, r.row, r.subrow) == ("12345", 67, None, 8, 1)
    assert r.ledger_code == "350000012345"
    r = swedpop.parse_roteman_id("00012003A011")
    assert (r.page, r.page_suffix, r.row, r.subrow) == (3, "A", 1, 1)
    for bad in ("23450670081", "1234506700810", "12345067008x", "1234506a0081"):
        with pytest.raises(ValueError):
            swedpop.parse_roteman_id(bad)


def test_inventory_and_missing_file(tmp_path):
    make_export(tmp_path / "raw")
    inv = swedpop.inventory(tmp_path / "raw")
    person = next(t for t in inv if t["table"] == "person")
    assert person["utf8_bom"] and person["columns"][:2] == ["ID_D", "ID_I"]
    (tmp_path / "raw" / "income.csv").unlink()
    with pytest.raises(swedpop.SwedPopError, match="income"):
        swedpop.inventory(tmp_path / "raw")


def test_roteman_view_keeps_leading_zeros_and_page_table(tmp_path):
    make_export(tmp_path / "raw")
    con = swedpop.connect(tmp_path / "raw")
    assert con.execute("SELECT min(ROTEMAN_ID) FROM rotemanid").fetchone()[0] == "000120030010"
    page = swedpop.page_table(con, "00012", 3)
    assert [(r["row_no"], r["subrow"], r["page_suffix"]) for r in page] == [
        (1, 0, "0"),
        (1, 1, "A"),
    ]
    assert page[0]["BIRTH_YEAR"] == "1850"


def test_explore_aggregates(tmp_path):
    make_export(tmp_path / "raw")
    stats = swedpop_explore.run(tmp_path / "raw", tmp_path / "out", None)
    lk, q = stats["linkage"], stats["quality"]
    assert lk["roteman_id_patterns"] == {"999999999999": 2, "99999999A999": 1}
    assert lk["records_with_matching_observation_ledger"] == 3
    assert lk["row_values_outside_1_27"] == {}
    assert lk["individual_twice_in_one_ledger"] == 1
    assert q["invalid_birth_calendar_dates"] == 1  # 1895-02-29
    assert q["birth_estimated_with_jan_1"] == 1
    assert stats["ardis_compatibility"]["before_ardis_min"] == 2
    assert stats["ardis_compatibility"]["digit_by_position"][1] == {"8": 3}
    assert json.loads((tmp_path / "out" / "stats.json").read_text(encoding="utf-8"))["tables"]
    assert (tmp_path / "out" / "plots" / "birth_year_records.png").exists()
