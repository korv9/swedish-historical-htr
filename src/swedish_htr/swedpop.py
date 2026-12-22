"""SwedPop Rotemannen rectangular export: file inventory, DuckDB views, ROTEMAN_ID parsing.

Data governance: SwedPop data is individual-level and restricted. It stays in the
gitignored ``data/`` folder, is never uploaded (no workflow reads it), and only
aggregates leave this module. See docs/datasets/swedpop.md.

ROTEMAN_ID layout (verified on the 2026-01-15 v2.0 export, see
docs/datasets/swedpop-archival-linkage.md):

    LLLLL PPP S RR U     e.g. 12345 067 0 08 1 (synthetic)
    ledger page suffix row sub-row

- ledger: 5 digits, equals OBSERVATION.LEDGER without its constant ``3500000`` prefix
- page: 3 digits; suffix ``0`` = none, otherwise a letter (an inserted page)
- row: printed row 01-27 (00, 28 and 81 also occur and are reported as anomalies)
- sub-row: 0 for the first person on a printed row, 1-5 for further persons on it
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import re
from pathlib import Path

import duckdb

TABLES = (
    "metadata",
    "person",
    "rotemanid",
    "observation",
    "occupation",
    "civilstatus",
    "income",
    "deathcause",
)
DOCUMENTATION = "Documentation SwedPop rectangular files.pdf"
LEDGER_PREFIX = "3500000"
ROTEMAN_ID_RE = re.compile(r"^(\d{5})(\d{3})([0-9A-Z])(\d{2})(\d)$")
# The same layout in DuckDB SQL; capture groups 1-5 as in ROTEMAN_ID_RE.
ROTEMAN_ID_SQL = r"^(\d{5})(\d{3})([0-9A-Z])(\d{2})(\d)$"


class SwedPopError(RuntimeError):
    """The export is missing files or does not have the documented structure."""


@dataclasses.dataclass(frozen=True)
class RotemanId:
    ledger: str
    page: int
    page_suffix: str | None
    row: int
    subrow: int

    @property
    def ledger_code(self) -> str:
        """The value of OBSERVATION.LEDGER for this ledger."""
        return LEDGER_PREFIX + self.ledger


def parse_roteman_id(value: str) -> RotemanId:
    """Split a ROTEMAN_ID; raises ValueError for anything not matching the verified layout."""
    m = ROTEMAN_ID_RE.match(value)
    if not m:
        raise ValueError(f"not a ROTEMAN_ID: {value!r}")
    ledger, page, suffix, row, sub = m.groups()
    return RotemanId(ledger, int(page), None if suffix == "0" else suffix, int(row), int(sub))


def inventory(raw: Path) -> list[dict[str, object]]:
    """Size, BOM, delimiter and header of every export file (reads only the first line)."""
    out = []
    for t in TABLES:
        path = raw / f"{t}.csv"
        if not path.exists():
            raise SwedPopError(f"missing {path}")
        with path.open("rb") as f:
            first = f.readline()
        bom = first.startswith(b"\xef\xbb\xbf")
        header = first.removeprefix(b"\xef\xbb\xbf").decode("utf-8").rstrip("\r\n")
        out.append(
            {
                "table": t,
                "bytes": path.stat().st_size,
                "utf8_bom": bom,
                "crlf": first.endswith(b"\r\n"),
                "columns": header.split(";"),
            }
        )
    return out


def connect(raw: Path, memory_limit: str = "6GB") -> duckdb.DuckDBPyConnection:
    """In-memory DuckDB with one VARCHAR view per CSV (keeps leading zeros; nothing copied)."""
    con = duckdb.connect()
    con.execute(f"SET memory_limit='{memory_limit}'; SET preserve_insertion_order=false")
    for t in TABLES:
        path = (raw / f"{t}.csv").as_posix()
        if not Path(path).exists():
            raise SwedPopError(f"missing {path}")
        con.execute(
            f"CREATE VIEW {t} AS SELECT * FROM read_csv('{path}', delim=';', header=true, "
            "all_varchar=true, quote='\"', strict_mode=true)"
        )
    con.execute(
        f"""CREATE VIEW roteman AS SELECT *,
            regexp_extract(ROTEMAN_ID, '{ROTEMAN_ID_SQL}', 1) AS ledger,
            TRY_CAST(regexp_extract(ROTEMAN_ID, '{ROTEMAN_ID_SQL}', 2) AS INT) AS page,
            regexp_extract(ROTEMAN_ID, '{ROTEMAN_ID_SQL}', 3) AS page_suffix,
            TRY_CAST(regexp_extract(ROTEMAN_ID, '{ROTEMAN_ID_SQL}', 4) AS INT) AS row_no,
            TRY_CAST(regexp_extract(ROTEMAN_ID, '{ROTEMAN_ID_SQL}', 5) AS INT) AS subrow
        FROM rotemanid"""
    )
    return con


def page_table(con: duckdb.DuckDBPyConnection, ledger: str, page: int) -> list[dict[str, object]]:
    """Registered birth dates of one ledger page, by row. Individual-level: local use only."""
    cur = con.execute(
        """SELECT r.ROTEMAN_ID, r.row_no, r.subrow, r.page_suffix, p.BIRTH_YEAR, p.BIRTH_MONTH,
                  p.BIRTH_DAY, p.BIRTH_ESTIMATION, p.BIRTH_DATE_TYPE, r.ROTEMAN_YEAR
           FROM roteman r JOIN person p USING (ID_I)
           WHERE r.ledger = ? AND r.page = ? ORDER BY r.ROTEMAN_ID""",
        [ledger, page],
    )
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r, strict=True)) for r in cur.fetchall()]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Inventory of the SwedPop export (no data printed).")
    ap.add_argument("--raw", type=Path, default=Path("data/raw"))
    a = ap.parse_args(argv)
    print(json.dumps(inventory(a.raw), indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
