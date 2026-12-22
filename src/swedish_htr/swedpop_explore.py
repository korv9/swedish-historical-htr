"""Aggregate profiling, data quality and ARDIS compatibility for the SwedPop export.

Usage:
    python -m swedish_htr.swedpop_explore --raw data/raw --out data/swedpop/report

Writes only aggregates (stats.json, report.md, plots/) to a gitignored folder. Reports
stay local until their publication suitability has been reviewed (docs/datasets/swedpop.md).
"""

from __future__ import annotations

import argparse
import csv
import json
import time
from collections import Counter
from pathlib import Path

import duckdb

from swedish_htr.swedpop import connect, inventory

ARDIS_MIN, ARDIS_MAX = 1891, 1978


def _rows(con: duckdb.DuckDBPyConnection, sql: str) -> list[tuple]:
    return con.execute(sql).fetchall()


def _one(con: duckdb.DuckDBPyConnection, sql: str) -> object:
    return con.execute(sql).fetchone()[0]


def _dist(con: duckdb.DuckDBPyConnection, sql: str) -> dict[str, int]:
    return {str(k): int(v) for k, v in _rows(con, sql)}


def _quantiles(con: duckdb.DuckDBPyConnection, sub: str) -> dict[str, float]:
    q = _rows(con, f"SELECT min(n), quantile_cont(n,[0.1,0.5,0.9,0.99]), max(n) FROM ({sub})")[0]
    return {
        "min": q[0],
        "p10": q[1][0],
        "p50": q[1][1],
        "p90": q[1][2],
        "p99": q[1][3],
        "max": q[2],
    }


def ardis_years(manifest: Path) -> Counter:
    with manifest.open(encoding="utf-8", newline="") as f:
        return Counter(int(r["year"]) for r in csv.DictReader(f))


def profile_tables(con: duckdb.DuckDBPyConnection, tables: list[dict]) -> dict:
    out = {}
    for t in tables:
        cols = t["columns"]
        agg = ", ".join(
            ["count(*)", 'count(DISTINCT "ID_I")' if "ID_I" in cols else "NULL"]
            + [f'count("{c}")' for c in cols]
            + [f'count(DISTINCT "{c}")' for c in cols]
        )
        r = _rows(con, f"SELECT {agg} FROM {t['table']}")[0]
        n, k = r[0], len(cols)
        out[t["table"]] = {
            "rows": n,
            "distinct_id_i": r[1],
            "columns": {
                c: {"non_null": r[2 + i], "distinct": r[2 + k + i]} for i, c in enumerate(cols)
            },
        }
    return out


def linkage(con: duckdb.DuckDBPyConnection) -> dict:
    con.execute(
        "CREATE TEMP TABLE obs_ledger AS SELECT DISTINCT ID_I, LEDGER FROM observation "
        "WHERE LEDGER IS NOT NULL"
    )
    return {
        "roteman_id_patterns": _dist(
            con,
            "SELECT regexp_replace(regexp_replace(ROTEMAN_ID,'[0-9]','9','g'),'[A-Za-z]','A','g'),"
            " count(*) FROM rotemanid GROUP BY 1 ORDER BY 2 DESC",
        ),
        "unparsed_roteman_ids": _one(con, "SELECT count(*) FROM roteman WHERE ledger = ''"),
        "roteman_id_unique": _one(
            con, "SELECT count(*) = count(DISTINCT ROTEMAN_ID) FROM rotemanid"
        ),
        "ledger_column_prefix_values": _dist(
            con, "SELECT substr(LEDGER,1,7), count(*) FROM obs_ledger GROUP BY 1"
        ),
        "ledgers_in_roteman_id": _one(con, "SELECT count(DISTINCT ledger) FROM roteman"),
        "ledgers_in_observation": _one(con, "SELECT count(DISTINCT LEDGER) FROM obs_ledger"),
        "roteman_ledgers_not_in_observation": _dist(
            con,
            "SELECT ledger, count(*) FROM roteman WHERE '3500000'||ledger NOT IN "
            "(SELECT LEDGER FROM obs_ledger) GROUP BY 1 ORDER BY 1",
        ),
        "records_with_matching_observation_ledger": _one(
            con,
            "SELECT count(*) FROM roteman r WHERE EXISTS (SELECT 1 FROM obs_ledger o "
            "WHERE o.ID_I = r.ID_I AND o.LEDGER = '3500000'||r.ledger)",
        ),
        "pages": _one(con, "SELECT count(DISTINCT (ledger, page, page_suffix)) FROM roteman"),
        "page_suffix_letters": _one(con, "SELECT count(*) FROM roteman WHERE page_suffix <> '0'"),
        "page_zero_records": _one(con, "SELECT count(*) FROM roteman WHERE page = 0"),
        "row_values_outside_1_27": _dist(
            con,
            "SELECT row_no, count(*) FROM roteman WHERE row_no NOT BETWEEN 1 AND 27 "
            "GROUP BY 1 ORDER BY 1",
        ),
        "subrow_values": _dist(con, "SELECT subrow, count(*) FROM roteman GROUP BY 1 ORDER BY 1"),
        "pages_per_ledger": _quantiles(
            con,
            "SELECT count(DISTINCT (page, page_suffix)) n FROM roteman GROUP BY ledger",
        ),
        "records_per_page": _quantiles(
            con, "SELECT count(*) n FROM roteman GROUP BY ledger, page, page_suffix"
        ),
        "records_per_individual": _quantiles(con, "SELECT count(*) n FROM rotemanid GROUP BY ID_I"),
        "ledgers_per_individual": _quantiles(
            con, "SELECT count(DISTINCT ledger) n FROM roteman GROUP BY ID_I"
        ),
        "individual_twice_in_one_ledger": _one(
            con,
            "SELECT count(*) FROM (SELECT 1 FROM roteman GROUP BY ID_I, ledger HAVING count(*) > 1)",
        ),
        "roteman_year_range": _rows(
            con, "SELECT min(ROTEMAN_YEAR), max(ROTEMAN_YEAR) FROM rotemanid"
        )[0],
        "roteman_date": _dist(
            con,
            "SELECT ROTEMAN_DATE_TYPE||' / '||ROTEMAN_ESTIMATION, count(*) FROM rotemanid GROUP BY 1",
        ),
    }


BIRTH_DATE = (
    "TRY_CAST(BIRTH_YEAR||'-'||lpad(BIRTH_MONTH,2,'0')||'-'||lpad(BIRTH_DAY,2,'0') AS DATE)"
)


def quality(con: duckdb.DuckDBPyConnection) -> dict:
    orphans = {
        t: _one(
            con,
            f"SELECT count(*) FROM {t} x WHERE NOT EXISTS (SELECT 1 FROM person p WHERE p.ID_I = x.ID_I)",
        )
        for t in ("rotemanid", "observation", "occupation", "civilstatus", "income", "deathcause")
    }
    return {
        "orphans_without_person": orphans,
        "persons_without_roteman_record": _one(
            con,
            "SELECT count(*) FROM person p WHERE NOT EXISTS (SELECT 1 FROM rotemanid r WHERE r.ID_I = p.ID_I)",
        ),
        "duplicate_person_id": _one(con, "SELECT count(*) - count(DISTINCT ID_I) FROM person"),
        "exact_duplicate_observation_rows": _one(
            con,
            "SELECT count(*) - (SELECT count(*) FROM (SELECT DISTINCT * FROM observation)) FROM observation",
        ),
        "observation_nr_repeated_within_individual": _one(
            con,
            "SELECT count(*) FROM (SELECT 1 FROM observation GROUP BY ID_I, OBSERVATION_NR HAVING count(*) > 1)",
        ),
        "birth_missing": _dist(
            con, "SELECT coalesce(BIRTH_MISSING,'(none)'), count(*) FROM person GROUP BY 1"
        ),
        "birth_date_type_estimation": _dist(
            con,
            "SELECT BIRTH_DATE_TYPE||' / '||coalesce(BIRTH_ESTIMATION,'(null)'), count(*) FROM person GROUP BY 1",
        ),
        "birth_estimated_with_jan_1": _one(
            con,
            "SELECT count(*) FROM person WHERE BIRTH_ESTIMATION='Estimated' AND BIRTH_MONTH='1' AND BIRTH_DAY='1'",
        ),
        "invalid_birth_calendar_dates": _one(
            con,
            f"SELECT count(*) FROM person WHERE BIRTH_YEAR IS NOT NULL AND {BIRTH_DATE} IS NULL",
        ),
        "death_before_birth_year": _one(
            con,
            "SELECT count(*) FROM person WHERE CAST(DEATH_YEAR AS INT) < CAST(BIRTH_YEAR AS INT)",
        ),
        "born_after_record_year": _one(
            con,
            "SELECT count(*) FROM rotemanid r JOIN person p USING (ID_I) "
            "WHERE CAST(p.BIRTH_YEAR AS INT) > CAST(r.ROTEMAN_YEAR AS INT)",
        ),
        "age_over_100_at_record": _one(
            con,
            "SELECT count(*) FROM rotemanid r JOIN person p USING (ID_I) "
            "WHERE CAST(r.ROTEMAN_YEAR AS INT) - CAST(p.BIRTH_YEAR AS INT) > 100",
        ),
        "observation_start_after_end": _one(
            con,
            "SELECT count(*) FROM observation WHERE CAST(START_YEAR AS INT) > CAST(END_YEAR AS INT)",
        ),
        "observation_without_ledger": _dist(
            con,
            "SELECT START_OBSERVATION||' -> '||END_OBSERVATION, count(*) FROM observation "
            "WHERE LEDGER IS NULL GROUP BY 1 ORDER BY 2 DESC",
        ),
    }


def distributions(con: duckdb.DuckDBPyConnection) -> dict:
    return {
        "sex": _dist(con, "SELECT SEX, count(*) FROM person GROUP BY 1 ORDER BY 2 DESC"),
        "birth_year_persons": _dist(
            con,
            "SELECT BIRTH_YEAR, count(*) FROM person WHERE BIRTH_YEAR IS NOT NULL GROUP BY 1 ORDER BY 1",
        ),
        "birth_year_records": _dist(
            con,
            "SELECT p.BIRTH_YEAR, count(*) FROM rotemanid r JOIN person p USING (ID_I) "
            "WHERE p.BIRTH_YEAR IS NOT NULL GROUP BY 1 ORDER BY 1",
        ),
        "death_year": _dist(
            con,
            "SELECT DEATH_YEAR, count(*) FROM person WHERE DEATH_YEAR IS NOT NULL GROUP BY 1 ORDER BY 1",
        ),
        "records_per_year": _dist(
            con, "SELECT ROTEMAN_YEAR, count(*) FROM rotemanid GROUP BY 1 ORDER BY 1"
        ),
        "individuals_per_year": _dist(
            con, "SELECT ROTEMAN_YEAR, count(DISTINCT ID_I) FROM rotemanid GROUP BY 1 ORDER BY 1"
        ),
        "age_at_record": _dist(
            con,
            "SELECT (CAST(r.ROTEMAN_YEAR AS INT) - CAST(p.BIRTH_YEAR AS INT)) // 5 * 5, count(*) "
            "FROM rotemanid r JOIN person p USING (ID_I) WHERE p.BIRTH_YEAR IS NOT NULL GROUP BY 1 ORDER BY 1",
        ),
        "birthplace_top25": _dist(
            con,
            "SELECT BIRTH_LOCATION_NAME, count(*) FROM person GROUP BY 1 ORDER BY 2 DESC LIMIT 25",
        ),
        "birthplace_distinct": _one(con, "SELECT count(DISTINCT BIRTH_LOCATION) FROM person"),
        "parish_observations": _dist(
            con,
            "SELECT PARISH_NAME, count(*) FROM observation WHERE PARISH_NAME IS NOT NULL GROUP BY 1 ORDER BY 2 DESC",
        ),
        "start_observation": _dist(
            con, "SELECT START_OBSERVATION, count(*) FROM observation GROUP BY 1"
        ),
        "end_observation": _dist(
            con, "SELECT END_OBSERVATION, count(*) FROM observation GROUP BY 1"
        ),
        "civil_status": _dist(
            con, "SELECT CIVIL_STATUS, count(*) FROM civilstatus GROUP BY 1 ORDER BY 2 DESC"
        ),
        "hisco_major_group_by_decade": [
            {"decade": d, "group": g, "n": n}
            for d, g, n in _rows(
                con,
                "SELECT CAST(OCCUPATION_YEAR AS INT)//10*10, CASE WHEN regexp_matches(OCCUPATION_HISCO,"
                " '^[0-9]+$') THEN substr(lpad(OCCUPATION_HISCO,5,'0'),1,1) ELSE 'non-numeric' END,"
                " count(*) FROM occupation GROUP BY 1,2 ORDER BY 1,2",
            )
        ],
        "hisco_top20": _dist(
            con,
            "SELECT OCCUPATION_HISCO||' ('||coalesce(mode(OCCUPATION_STANDARD),'no title')||')', "
            "count(*) FROM occupation GROUP BY OCCUPATION_HISCO ORDER BY 2 DESC LIMIT 20",
        ),
        "hisco_code_lengths": _dist(
            con, "SELECT length(OCCUPATION_HISCO), count(*) FROM occupation GROUP BY 1 ORDER BY 1"
        ),
        "occupation_standard_missing": _one(
            con, "SELECT count(*) FROM occupation WHERE OCCUPATION_STANDARD IS NULL"
        ),
        "income_years": _dist(con, "SELECT INCOME_YEAR, count(*) FROM income GROUP BY 1"),
        "poverty_status": _dist(con, "SELECT POVERTY_STATUS, count(*) FROM income GROUP BY 1"),
        "death_cause_top10": _dist(
            con,
            "SELECT DEATH_CAUSE_ICD10H, count(*) FROM deathcause GROUP BY 1 ORDER BY 2 DESC LIMIT 10",
        ),
    }


def ardis_compatibility(birth_years: dict[str, int], ardis: Counter | None) -> dict:
    """Compare per-record registered birth years with ARDIS label years."""
    years = {int(k): v for k, v in birth_years.items()}
    total = sum(years.values())
    digits = [Counter() for _ in range(4)]
    for y, n in years.items():
        for i, ch in enumerate(f"{y:04d}"):
            digits[i][ch] += n
    out: dict[str, object] = {
        "records_with_birth_year": total,
        "before_ardis_min": sum(n for y, n in years.items() if y < ARDIS_MIN),
        "in_ardis_range": sum(n for y, n in years.items() if ARDIS_MIN <= y <= ARDIS_MAX),
        "18xx": sum(n for y, n in years.items() if 1800 <= y < 1900),
        "19xx": sum(n for y, n in years.items() if y >= 1900),
        "17xx": sum(n for y, n in years.items() if y < 1800),
        "digit_by_position": [dict(sorted(c.items())) for c in digits],
    }
    if ardis:
        ap = {(f"{y:04d}"[1], f"{y:04d}"[2]) for y in ardis}
        out["ardis_years"] = len(ardis)
        out["records_year_seen_in_ardis"] = sum(n for y, n in years.items() if y in ardis)
        out["records_year_with_10plus_ardis_images"] = sum(
            n for y, n in years.items() if ardis.get(y, 0) >= 10
        )
        out["records_unseen_digit_pair_pos2_pos3"] = sum(
            n for y, n in years.items() if (f"{y:04d}"[1], f"{y:04d}"[2]) not in ap
        )
        out["ardis_digit_by_position"] = [
            dict(sorted(Counter(f"{y:04d}"[i] for y in ardis.elements()).items())) for i in range(4)
        ]
    return out


def ledger_ranking(con: duckdb.DuckDBPyConnection, ardis: Counter | None, top: int = 25) -> dict:
    """Per-ledger usability for external validation (aggregates; ledger ids are archive refs)."""
    in_ardis = ",".join(str(y) for y in sorted(ardis)) if ardis else "0"
    sql = f"""
        SELECT r.ledger, count(*) AS records, count(DISTINCT (r.page, r.page_suffix)) AS pages,
               min(r.ROTEMAN_YEAR) AS first_year, max(r.ROTEMAN_YEAR) AS last_year,
               avg((p.BIRTH_ESTIMATION = 'Exact')::INT) AS share_exact_birth,
               avg((CAST(p.BIRTH_YEAR AS INT) IN ({in_ardis}))::INT) AS share_ardis_year,
               avg((CAST(p.BIRTH_YEAR AS INT) < {ARDIS_MIN})::INT) AS share_before_1891,
               sum((r.row_no NOT BETWEEN 1 AND 27)::INT) AS row_anomalies,
               any_value(o.PARISH_NAME) AS parish, any_value(o.WARD) AS ward
        FROM roteman r JOIN person p USING (ID_I)
        LEFT JOIN (SELECT LEDGER, any_value(PARISH_NAME) PARISH_NAME, any_value(WARD) WARD
                   FROM observation WHERE LEDGER IS NOT NULL GROUP BY 1) o
          ON o.LEDGER = '3500000'||r.ledger
        GROUP BY r.ledger"""
    con.execute(f"CREATE TEMP TABLE ledger_stats AS {sql}")
    cols = [d[0] for d in con.execute("SELECT * FROM ledger_stats LIMIT 0").description]

    def pick(order: str, where: str = "TRUE") -> list[dict]:
        rows = _rows(con, f"SELECT * FROM ledger_stats WHERE {where} ORDER BY {order} LIMIT {top}")
        return [dict(zip(cols, r, strict=True)) for r in rows]

    return {
        "ledgers": _one(con, "SELECT count(*) FROM ledger_stats"),
        "first_year_distribution": _dist(
            con, "SELECT first_year, count(*) FROM ledger_stats GROUP BY 1 ORDER BY 1"
        ),
        "in_distribution_candidates": pick(
            "records * share_ardis_year * share_exact_birth DESC", "row_anomalies = 0"
        ),
        "out_of_distribution_candidates": pick(
            "records * share_before_1891 * share_exact_birth DESC", "row_anomalies = 0"
        ),
        "ledger_07393": pick("ledger", "ledger = '07393'"),
    }


def plot(stats: dict, out: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    out.mkdir(parents=True, exist_ok=True)
    d = stats["distributions"]

    def series(name: str, key: str, xlabel: str, ylabel: str = "count", kind: str = "bar") -> None:
        xs = [int(k) for k in d[key]]
        fig, ax = plt.subplots(figsize=(10, 3.5))
        (ax.bar if kind == "bar" else ax.plot)(xs, list(d[key].values()))
        ax.set(xlabel=xlabel, ylabel=ylabel)
        fig.tight_layout()
        fig.savefig(out / f"{name}.png", dpi=110)
        plt.close(fig)

    series(
        "birth_year_records", "birth_year_records", "registered birth year (per archival record)"
    )
    series("death_year", "death_year", "death year")
    series("records_per_year", "records_per_year", "ROTEMAN_YEAR (assigned record date)")
    series("age_at_record", "age_at_record", "age at record (5-year bins)")

    comp = stats["ardis_compatibility"]
    if "ardis_digit_by_position" in comp:
        fig, axes = plt.subplots(1, 4, figsize=(16, 3.5))
        for i, ax in enumerate(axes):
            sw, ar = comp["digit_by_position"][i], comp["ardis_digit_by_position"][i]
            keys = [str(k) for k in range(10)]
            tsw, tar = sum(sw.values()), sum(ar.values())
            ax.bar(
                [int(k) - 0.2 for k in keys],
                [sw.get(k, 0) / tsw for k in keys],
                0.4,
                label="SwedPop records",
            )
            ax.bar(
                [int(k) + 0.2 for k in keys],
                [ar.get(k, 0) / tar for k in keys],
                0.4,
                label="ARDIS images",
            )
            ax.set(title=f"position {i + 1}", xticks=range(10), ylabel="share")
        axes[0].legend(fontsize=8)
        fig.tight_layout()
        fig.savefig(out / "digit_by_position_vs_ardis.png", dpi=110)
        plt.close(fig)

    groups = {}
    for r in d["hisco_major_group_by_decade"]:
        groups.setdefault(r["group"], {})[r["decade"]] = r["n"]
    decades = sorted({r["decade"] for r in d["hisco_major_group_by_decade"]})
    fig, ax = plt.subplots(figsize=(10, 4))
    bottom = [0] * len(decades)
    for g, by in sorted(groups.items(), key=lambda kv: -sum(kv[1].values()))[:12]:
        vals = [by.get(x, 0) for x in decades]
        ax.bar(decades, vals, 8, bottom=bottom, label=str(g))
        bottom = [b + v for b, v in zip(bottom, vals, strict=True)]
    ax.set(xlabel="decade of occupation record", ylabel="occupation records")
    ax.legend(title="HISCO major group / code", fontsize=7, ncol=2)
    fig.tight_layout()
    fig.savefig(out / "hisco_major_by_decade.png", dpi=110)
    plt.close(fig)


def report(stats: dict) -> str:
    lk, q, c = stats["linkage"], stats["quality"], stats["ardis_compatibility"]
    lines = ["# SwedPop Rotemannen export: aggregate report (local, not for publication)", ""]
    lines += ["| Table | Rows | Distinct ID_I | Bytes |", "|---|---:|---:|---:|"]
    sizes = {t["table"]: t["bytes"] for t in stats["inventory"]}
    for t, v in stats["tables"].items():
        lines.append(f"| {t} | {v['rows']:,} | {v['distinct_id_i'] or ''} | {sizes[t]:,} |")
    lines += ["", "## Linkage", ""] + [f"- {k}: {v}" for k, v in lk.items()]
    lines += ["", "## Quality", ""] + [f"- {k}: {v}" for k, v in q.items()]
    lines += ["", "## ARDIS compatibility", ""] + [f"- {k}: {v}" for k, v in c.items()]
    lines += ["", "## Ledgers", "", f"- ledgers: {stats['ledgers']['ledgers']}"]
    for name in ("in_distribution_candidates", "out_of_distribution_candidates", "ledger_07393"):
        lines += ["", f"### {name}", ""]
        lines += [
            f"- {json.dumps(r, default=str, ensure_ascii=False)}" for r in stats["ledgers"][name]
        ]
    return "\n".join(lines) + "\n"


def run(raw: Path, out: Path, ardis_manifest: Path | None) -> dict:
    t0 = time.perf_counter()
    inv = inventory(raw)
    con = connect(raw)
    ardis = ardis_years(ardis_manifest) if ardis_manifest and ardis_manifest.exists() else None
    stats: dict[str, object] = {"inventory": inv, "tables": profile_tables(con, inv)}
    stats["linkage"] = linkage(con)
    stats["quality"] = quality(con)
    stats["distributions"] = distributions(con)
    stats["ardis_compatibility"] = ardis_compatibility(
        stats["distributions"]["birth_year_records"], ardis
    )
    stats["ledgers"] = ledger_ranking(con, ardis)
    stats["seconds"] = time.perf_counter() - t0
    out.mkdir(parents=True, exist_ok=True)
    (out / "stats.json").write_text(
        json.dumps(stats, indent=1, default=str, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    (out / "report.md").write_text(report(stats), encoding="utf-8", newline="\n")
    plot(stats, out / "plots")
    return stats


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--raw", type=Path, default=Path("data/raw"))
    ap.add_argument("--out", type=Path, default=Path("data/swedpop/report"))
    ap.add_argument("--ardis-manifest", type=Path, default=Path("data/ardis/manifest.csv"))
    a = ap.parse_args(argv)
    stats = run(a.raw, a.out, a.ardis_manifest)
    print(f"wrote {a.out} in {stats['seconds']:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
