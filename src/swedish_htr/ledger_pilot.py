"""Sprint 1.4 pilot: birth-year cell extraction from ledger 07393 and alignment to SwedPop.

Outputs (all under the gitignored output directory):

- `cells.csv`, `pages.json`, `crops/`: geometry only (CC BY source images, our annotations).
- `evaluation.json`: geometric accuracy on the reserved, independently annotated folios.
- `figures/public/`: publication-safe figures (no SwedPop information).
- `alignment.csv`, `linkage.json`, `review/`, `figures/local/`: SwedPop-derived and
  individual-level; local only, never committed or uploaded.

SwedPop birth years are weak reference labels. Nothing here reads handwriting: no model
prediction is used to establish a label.
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import textwrap
import tomllib
from collections import Counter
from pathlib import Path

import cv2
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from swedish_htr import ledger_table as lt

EMPTY_INK = 0.012  # below: no handwriting in the writing band (calibrated on development folios)
FAINT_INK = (0.012, 0.025)
CREDIT = "Source: Stockholms stadsarkiv, Rotemansarkivet, via Stockholmskällan (post 8502), CC BY."
OVERLAY = "Modified: cropped and scaled; coloured overlays are our geometric annotations."


def load_config(path: Path) -> dict:
    with path.open("rb") as f:
        return tomllib.load(f)


def process(cfg: dict, root: Path, out: Path) -> tuple[list[dict], list[dict]]:
    """Run the CV pipeline on every folio; write crops. Returns page and cell records."""
    doc = cfg["document"]
    jpegs = lt.extract_pages(root / doc["pdf"])
    (out / "crops" / "original").mkdir(parents=True, exist_ok=True)
    (out / "crops" / "preprocessed").mkdir(parents=True, exist_ok=True)
    evaluation = set(cfg["split"]["evaluation_folios"])
    method = cfg.get("method", {}).get("rows", "v2")  # v2: Sprint 1.4; v3: Sprint 1.5
    pages, cells = [], []
    for folio in range(1, doc["folios"] + 1):
        pdf_page = folio + doc["first_folio_pdf_page"] - 1
        image = lt.decode(jpegs[pdf_page - 1])
        page = {
            "folio": folio,
            "pdf_page": pdf_page,
            "split": "evaluation" if folio in evaluation else "development",
            "width": image.shape[1],
            "height": image.shape[0],
            "seams": lt.seam_offsets(image),
        }
        diagnostics: dict = {}
        try:
            if method == "v3":
                grid, diagnostics = lt.detect_grid_v3(image, [s[0] for s in page["seams"]])
            else:
                grid = lt.detect_grid(image)
        except lt.LedgerTableError as e:
            page |= {"processed": False, "error": str(e)}
            pages.append(page)
            continue
        col_slope = float(np.median([c.b for c in grid.columns]))
        row_slope = float(np.median([r.b for r in grid.rows]))
        page |= {
            "processed": True,
            "flags": grid.flags,
            "row_pitch": grid.row_spacing,
            "rows_measured": sum(r.measured > 0 for r in grid.rows),
            "row_boundaries": len(grid.rows),
            "columns_found": len(grid.columns),
            "skew_deg_vertical": round(float(np.degrees(np.arctan(col_slope))), 3),
            "skew_deg_horizontal": round(float(np.degrees(np.arctan(row_slope))), 3),
            "grid": {
                "rows": [[r.a, r.b, r.measured] for r in grid.rows],
                "columns": [[c.a, c.b, c.measured, c.residual] for c in grid.columns],
            },
        }
        if diagnostics:
            page["diagnostics"] = diagnostics
        pages.append(page)
        if method == "v3":
            scored = lt.score_cells_v3(image, grid, *lt.BIRTH_YEAR_COLUMN)
        else:
            scored = [(c, None, None) for c in lt.score_cells(image, grid, *lt.BIRTH_YEAR_COLUMN)]
        for cell, content, coverage in scored:
            cell_id = f"{doc['ledger']}-f{folio:03d}-r{cell.row:02d}-c04"
            original, pre = lt.crop(image, cell)
            o_path = out / "crops" / "original" / f"{cell_id}.png"
            p_path = out / "crops" / "preprocessed" / f"{cell_id}.png"
            cv2.imwrite(str(o_path), original)
            cv2.imwrite(str(p_path), pre)
            flags = list(cell.flags)
            if cell.ink_fraction < EMPTY_INK:
                flags.append("empty")
            if FAINT_INK[0] <= cell.ink_fraction < FAINT_INK[1]:
                flags.append("faint_or_overflow")
            if cell.red_fraction >= 0.01:
                flags.append("red_overlay")
            if cell.struck_through:
                flags.append("struck_through_line")
            extra = {}
            if content is not None:  # v3: content flags kept apart from geometry
                extra = {"content_flags": ";".join(content), "second_entry_coverage": coverage}
            cells.append(
                {
                    "cell_id": cell_id,
                    "document_id": doc["document_id"],
                    "ledger": doc["ledger"],
                    "original_page_number": folio,
                    "pdf_page_number": pdf_page,
                    "split": page["split"],
                    "printed_row_number": cell.row,
                    "column_id": "4_birth_year",
                    "bbox_x0": cell.bbox[0],
                    "bbox_y0": cell.bbox[1],
                    "bbox_x1": cell.bbox[2],
                    "bbox_y1": cell.bbox[3],
                    "quad": json.dumps(np.round(cell.quad, 1).tolist()),
                    "extraction_method": f"template-columns+dp-rows/{method}",
                    "geometric_confidence": cell.confidence,
                    "geometric_status": cell.geometric_status,
                    "ink_fraction": round(cell.ink_fraction, 4),
                    "red_fraction": round(cell.red_fraction, 4),
                    "quality_flags": ";".join(flags),
                    "original_crop": o_path.relative_to(out).as_posix(),
                    "preprocessed_crop": p_path.relative_to(out).as_posix(),
                }
                | extra
            )
    return pages, cells


def evaluate(pages: list[dict], annotation: dict) -> dict:
    """Geometric accuracy on the annotated folios (row indexing and column borders)."""
    by_folio = {p["folio"]: p for p in pages}
    result: dict = {"folios": {}}
    contained = total = nearest_total = 0
    offsets: list[float] = []
    col_err: list[float] = []
    for folio_s, ann in annotation["folios"].items():
        page = by_folio.get(int(folio_s))
        if not page or not page.get("processed"):
            result["folios"][folio_s] = {"processed": False}
            continue
        rows = [lt.Line(a, b, m) for a, b, m in page["grid"]["rows"]]
        cols = [lt.Line(a, b, m, r) for a, b, m, r in page["grid"]["columns"]]
        x_number = 30.0  # printed row numbers sit in the left margin
        hits, nearest, offs = 0, 0, []
        bounds = [r.at(x_number) for r in rows]
        for k, y in enumerate(ann["row_number_center_y"], 1):
            top, bottom = bounds[k - 1], bounds[k]
            hits += top < y <= bottom + 3
            # Post-hoc (added after the v1 evaluation): numbers are printed just above the
            # lower ruling, so the nearest boundary must be B_k; this detects whole-row
            # (off-by-one) errors independently of the +3 px containment tolerance.
            nearest += int(np.argmin([abs(b - y) for b in bounds])) == k
            offs.append(bottom - y)
        errs = []
        for where in ("top", "bottom"):
            pt = ann["birth_year_column_x"].get(where)
            if pt:
                errs += [
                    abs(cols[3].at(pt["y"]) - pt["left"]),
                    abs(cols[4].at(pt["y"]) - pt["right"]),
                ]
        contained += hits
        nearest_total += nearest
        total += len(ann["row_number_center_y"])
        offsets += offs
        col_err += errs
        result["folios"][folio_s] = {
            "rows_correctly_indexed": hits,
            "rows_nearest_boundary_correct_posthoc": nearest,
            "rows_annotated": len(ann["row_number_center_y"]),
            "boundary_minus_number_center_px": {
                "median": round(float(np.median(offs)), 1),
                "min": round(min(offs), 1),
                "max": round(max(offs), 1),
            },
            "column_border_abs_error_px": [round(e, 1) for e in errs],
        }
    result["rows_correctly_indexed"] = contained
    result["rows_nearest_boundary_correct_posthoc"] = nearest_total
    result["rows_annotated"] = total
    if offsets:
        med = float(np.median(offsets))
        result["boundary_minus_number_center_px"] = {
            "median": round(med, 1),
            "mad": round(float(np.median(np.abs(np.array(offsets) - med))), 1),
            "max_abs_deviation_from_median": round(
                float(np.max(np.abs(np.array(offsets) - med))), 1
            ),
        }
    if col_err:
        result["column_border_abs_error_px"] = {
            "mean": round(float(np.mean(col_err)), 1),
            "max": round(max(col_err), 1),
            "n": len(col_err),
        }
    result["annotation_uncertainty_px"] = annotation["uncertainty_px"]
    return result


def align(cells: list[dict], records: list[dict], folios: int) -> tuple[list[dict], list[dict]]:
    """Link SwedPop records to cells through ROTEMAN_ID page/row. Never forces 1:1."""

    def suffix(r: dict) -> str:
        # ROTEMAN_ID character 9: "0" means no inserted-page letter.
        return "" if r["page_suffix"] in (None, "", "0") else str(r["page_suffix"])

    by_cell = {(c["original_page_number"], c["printed_row_number"]): c for c in cells}
    per_row = Counter((r["page"], r["row_no"]) for r in records if not suffix(r))
    out = []
    for r in records:
        page, row = r["page"], r["row_no"]
        cell = by_cell.get((page, row)) if not suffix(r) else None
        reasons = []
        if suffix(r):
            reasons.append("page_suffix_not_in_scan")
        elif not 1 <= page <= folios:
            reasons.append("page_not_in_scan")
        elif not 1 <= row <= lt.ROWS:
            reasons.append("row_out_of_range")
        elif cell is None:
            reasons.append("page_not_processed")
        geometric = cell["geometric_status"] if cell else "none"
        flags = cell["quality_flags"].split(";") if cell and cell["quality_flags"] else []
        if cell is None:
            register = "unmatched"
        elif geometric == "rejected":
            register = "unmatched"
            reasons.append("cell_rejected")
        else:
            register = "linked"
            if per_row[(page, row)] > 1:
                register = "ambiguous"
                reasons.append(f"{per_row[(page, row)]}_records_on_printed_row")
            if "empty" in flags:
                register = "ambiguous"
                reasons.append("record_but_empty_cell")
        if geometric == "rejected":
            validation = "rejected"
        elif register == "unmatched":
            validation = "unmatched"
        elif register == "ambiguous":
            validation = "ambiguous"
        elif geometric == "verified":
            validation = "geometrically_verified"
        else:
            validation = "register_linked"
        out.append(
            {
                "roteman_id": r["ROTEMAN_ID"],
                "original_page_number": page,
                "page_suffix": suffix(r),
                "printed_row_number": row,
                "subrow": r["subrow"],
                "cell_id": cell["cell_id"] if cell else "",
                "field_name": "birth_year",
                "reference_value": r["BIRTH_YEAR"] or "",
                "reference_quality": f"{r['BIRTH_DATE_TYPE']}/{r['BIRTH_ESTIMATION']}",
                "linkage_method": "roteman_id_page_row",
                "geometric_status": geometric,
                "geometric_confidence": cell["geometric_confidence"] if cell else 0.0,
                "register_status": register,
                "transcription_status": "unverified",
                "validation_status": validation,
                "reasons": ";".join(reasons),
                "cell_flags": ";".join(flags),
            }
        )
    linked = {(a["original_page_number"], a["printed_row_number"]) for a in out if a["cell_id"]}
    orphans = [
        {"cell_id": c["cell_id"], "reason": "ink_without_record"}
        for c in cells
        if (c["original_page_number"], c["printed_row_number"]) not in linked
        and "empty" not in c["quality_flags"].split(";")
    ]
    return out, orphans


def ledger_records(raw: Path, ledger: str) -> list[dict]:
    from swedish_htr import swedpop

    con = swedpop.connect(raw)
    pages = [
        int(p)
        for (p,) in con.execute(
            "SELECT DISTINCT page FROM roteman WHERE ledger = ?", [ledger]
        ).fetchall()
    ]
    records = []
    for page in sorted(pages):
        for r in swedpop.page_table(con, ledger, page):
            records.append(
                r | {"page": page, "row_no": int(r["row_no"]), "subrow": int(r["subrow"])}
            )
    return records


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        if not rows:
            return
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def review_sheet(out: Path, alignment: list[dict]) -> None:
    """Local HTML sheet and CSV for yes/no verification: does the crop show the registered year?

    The reviewer compares digits against a given value instead of transcribing, and the
    queue puts ambiguous and uncertain cases first."""
    order = {"ambiguous": 0, "register_linked": 1, "geometrically_verified": 2}
    queue = sorted(
        (a for a in alignment if a["cell_id"]),
        key=lambda a: (order.get(a["validation_status"], 3), a["cell_id"]),
    )
    rows = [
        {
            "roteman_id": a["roteman_id"],
            "cell_id": a["cell_id"],
            "registered_year": a["reference_value"],
            "validation_status": a["validation_status"],
            "decision": "",  # agree | disagree | illegible | other_row
            "reviewer": "",
            "note": "",
        }
        for a in queue
    ]
    write_csv(out / "review" / "review.csv", rows)

    def row(a: dict) -> str:
        cid = html.escape(a["cell_id"])
        cells = [
            cid,
            f'<img src="../crops/original/{cid}.png" height="90">',
            f'<span style="font-size:28px">{html.escape(str(a["reference_value"]))}</span>',
            html.escape(a["validation_status"]),
            html.escape(a["reasons"]),
        ]
        return "<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>"

    header = "".join(f"<th>{h}</th>" for h in ("cell", "crop", "registered", "status", "reasons"))
    (out / "review" / "review.html").write_text(
        "<!DOCTYPE html><meta charset='utf-8'><title>Birth-year review (local)</title>"
        "<p>Local only: contains SwedPop-derived values. For each crop, decide whether the "
        "handwritten year equals the registered year; record agree / disagree / illegible / "
        "other_row in review.csv.</p>"
        f"<table border=1 cellpadding=4><tr>{header}</tr>{''.join(row(a) for a in queue)}</table>",
        encoding="utf-8",
    )


TITLE_PT, CREDIT_PT = 10, 7


def _wrap(text: str, width_in: float, pt: float) -> tuple[str, float]:
    """Wrapped text and its height in inches (DejaVu Sans averages about 0.55 em per character)."""
    lines = textwrap.wrap(text, int(width_in * 72 / (0.55 * pt)))
    return "\n".join(lines), len(lines) * pt * 1.25 / 72


def _credit(fig: plt.Figure, modified: str, pt: float = CREDIT_PT) -> float:
    """Draw the CC BY credit at the bottom; return its height in inches including margins."""
    text, height = _wrap(f"{CREDIT} {modified}", fig.get_figwidth() - 0.2, pt)
    fig.text(
        0.1 / fig.get_figwidth(),
        0.06 / fig.get_figheight(),
        text,
        fontsize=pt,
        color="0.25",
        ha="left",
        va="bottom",
    )
    return height + 0.12


def _layout(width: float, img_h: float, title: str, modified: str) -> tuple[plt.Figure, plt.Axes]:
    """Figure with title band, image axes and credit band laid out in inches: nothing overlaps."""
    title_text, title_h = _wrap(title, width - 0.3, TITLE_PT)
    _, credit_h = _wrap(f"{CREDIT} {modified}", width - 0.2, CREDIT_PT)
    top, bottom = title_h + 0.16, credit_h + 0.12
    height = img_h + top + bottom
    fig = plt.figure(figsize=(width, height), dpi=300)
    fig.text(0.5, 1 - 0.08 / height, title_text, fontsize=TITLE_PT, ha="center", va="top")
    _credit(fig, modified)
    return fig, fig.add_axes((0, bottom / height, 1, img_h / height))


def _rgb(img: np.ndarray) -> np.ndarray:
    return img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2RGB)


def public_figures(
    cfg: dict, root: Path, out: Path, pages: list[dict], cells: list[dict], folio: int
) -> list[Path]:
    """Publication-safe figures: CC BY scans plus our geometry only."""
    doc = cfg["document"]
    fig_dir = out / "figures" / "public"
    fig_dir.mkdir(parents=True, exist_ok=True)
    page = next(p for p in pages if p["folio"] == folio)
    image = lt.decode(lt.extract_pages(root / doc["pdf"])[page["pdf_page"] - 1])
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    binary = lt.binarize(gray)
    h, v = lt.line_masks(binary)
    rows = [lt.Line(a, b, m) for a, b, m in page["grid"]["rows"]]
    cols = [lt.Line(a, b, m, r) for a, b, m, r in page["grid"]["columns"]]
    x_max = int(cols[-1].at(0)) + 60
    paths = []

    def save(
        name: str, img: np.ndarray, title: str, width: float = 4.5, modified: str = OVERLAY
    ) -> None:
        hgt, wid = img.shape[:2]
        fig, ax = _layout(width, width * hgt / wid, title, modified)
        ax.imshow(_rgb(img), cmap="gray")
        ax.set_axis_off()
        p = fig_dir / name
        fig.savefig(p, pil_kwargs={"quality": 88})
        plt.close(fig)
        paths.append(p)

    left = image[:, :x_max]
    save(
        "01_original.jpg",
        left,
        f"Ledger 07393, folio {folio} (PDF page {page['pdf_page']}): original scan, left strip",
        modified="Modified: cropped to the left strip and scaled; pixels otherwise unchanged.",
    )
    save(
        "02_preprocessed.jpg",
        lt.normalize(gray)[:, :x_max],
        "Background-normalised grayscale",
        modified="Modified: converted to grayscale, divided by a morphological background "
        "estimate, cropped and scaled.",
    )
    lines = np.dstack([np.zeros_like(h), v, h])[:, :x_max]
    save(
        "03_detected_lines.jpg",
        cv2.addWeighted(left, 0.35, lines, 0.9, 0),
        "Ruling masks: horizontal (red), vertical (green)",
        modified="Modified: darkened to 35 % and overlaid with our binarised ruling masks; "
        "cropped and scaled.",
    )
    grid_img = left.copy()
    for c in cols:
        cv2.line(
            grid_img, (int(c.at(0)), 0), (int(c.at(gray.shape[0])), gray.shape[0]), (200, 60, 0), 2
        )
    for r in rows:
        color = (0, 0, 220) if r.measured else (0, 170, 255)
        cv2.line(grid_img, (0, int(r.at(0))), (x_max, int(r.at(x_max))), color, 2)
    save(
        "04_reconstructed_grid.jpg",
        grid_img,
        "Reconstructed grid: columns (blue), row boundaries measured (red) / interpolated (orange)",
    )
    band = left[:, max(0, int(cols[1].at(0)) - 40) : int(cols[7].at(0)) + 40].copy()
    off = max(0, int(cols[1].at(0)) - 40)
    for k, r in enumerate(rows):
        y = int(r.at(off + band.shape[1] / 2))
        cv2.line(band, (0, y), (band.shape[1], y), (0, 0, 220) if r.measured else (0, 170, 255), 2)
        cv2.putText(band, f"B{k}", (2, y - 3), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 150), 1)
    save(
        "05_row_boundaries.jpg",
        band,
        "Row boundaries B0-B27 (dynamic programming over the ruling profile)",
        width=3.2,
    )
    page_cells = [c for c in cells if c["original_page_number"] == folio]
    hl = left.copy()
    overlay = hl.copy()
    for c in page_cells:
        quad = np.array(json.loads(c["quad"]), np.int32)
        cv2.fillConvexPoly(overlay, quad, (0, 200, 255))
    hl = cv2.addWeighted(overlay, 0.35, hl, 0.65, 0)
    save("06_birth_year_column.jpg", hl, "Column 4 (birth year) highlighted")
    tiles = [cv2.imread(str(out / c["original_crop"])) for c in page_cells]
    tw, th = max(t.shape[1] for t in tiles), max(t.shape[0] for t in tiles)
    pad = [
        cv2.copyMakeBorder(
            t, 0, th - t.shape[0], 0, tw - t.shape[1], cv2.BORDER_CONSTANT, value=(255, 255, 255)
        )
        for t in tiles
    ]
    pad += [np.full((th, tw, 3), 255, np.uint8)] * (-len(pad) % 9)
    sheet = np.vstack([np.hstack(pad[i : i + 9]) for i in range(0, len(pad), 9)])
    save(
        "07_extracted_cells.jpg",
        sheet,
        f"Extracted birth-year cells, folio {folio}, rows 1-27 (original pixels)",
        modified="Modified: cropped to our detected cells, tiled on white, scaled.",
    )
    status = left.copy()
    for c in page_cells:
        quad = np.array(json.loads(c["quad"]), np.int32)
        color = {"verified": (0, 170, 0), "uncertain": (0, 140, 255), "rejected": (0, 0, 220)}[
            c["geometric_status"]
        ]
        cv2.polylines(status, [quad], True, color, 3)
    save(
        "08_geometric_status.jpg",
        status,
        "Cell geometry only: verified (green), uncertain (orange), rejected (red)",
    )
    paths.append(overview(fig_dir, left, grid_img, hl, tiles, rows, (off, off + band.shape[1])))
    fig, ax = plt.subplots(figsize=(6, 3.2), dpi=250)
    folios = [p["folio"] for p in pages]
    counts = {
        s: [
            sum(1 for c in cells if c["original_page_number"] == f and c["geometric_status"] == s)
            for f in folios
        ]
        for s in ("verified", "uncertain", "rejected")
    }
    bottom = np.zeros(len(folios))
    for s, color in (("verified", "#2a9d3a"), ("uncertain", "#f39c12"), ("rejected", "#c0392b")):
        ax.bar(folios, counts[s], bottom=bottom, color=color, label=f"geometry {s}")
        bottom += counts[s]
    for p in pages:
        if p["split"] == "evaluation":
            ax.annotate("eval", (p["folio"], 27.5), ha="center", fontsize=7)
    ax.set_xlabel("original folio")
    ax.set_ylabel("birth-year cells (of 27)")
    ax.set_xticks(folios)
    ax.set_ylim(0, 30)
    ax.legend(fontsize=7, ncol=3, loc="lower right")
    ax.set_title("Cell extraction coverage by page (geometry only)", fontsize=10)
    credit_h = _credit(fig, "Counts measured by our pipeline on these scans; no register data.")
    fig.tight_layout(rect=(0, credit_h / fig.get_figheight(), 1, 1))
    p = fig_dir / "09_coverage_by_page.png"
    fig.savefig(p)
    plt.close(fig)
    paths.append(p)
    return paths


def overview(
    fig_dir: Path,
    left: np.ndarray,
    grid_img: np.ndarray,
    highlighted: np.ndarray,
    tiles: list[np.ndarray],
    rows: list[lt.Line],
    x_range: tuple[int, int],
) -> Path:
    """One-row summary of the extraction: scan, grid detail, column detail, extracted cells."""
    x0, x1 = x_range
    y1 = int(rows[min(13, len(rows) - 1)].at((x0 + x1) / 2)) + 10
    marked = left.copy()
    cv2.rectangle(marked, (x0, 0), (x1, y1), (0, 0, 0), 6)
    tw, th = max(t.shape[1] for t in tiles), max(t.shape[0] for t in tiles)
    gap = 6
    cells = np.full((9 * (th + gap) - gap, 3 * (tw + gap) - gap, 3), 255, np.uint8)
    for i, t in enumerate(tiles):  # column-major: rows 1-9, 10-18, 19-27
        y, x = (i % 9) * (th + gap), (i // 9) * (tw + gap)
        cells[y : y + t.shape[0], x : x + t.shape[1]] = t
    panels = [
        (marked, "1  Original scan"),
        (grid_img[:y1, x0:x1], "2  Reconstructed grid"),
        (highlighted[:y1, x0:x1], "3  Birth-year column"),
        (cells, "4  Cells, rows 1-27"),
    ]
    title = (
        "Ledger 07393, folio 5: scanned page to extracted birth-year cells "
        "(2 and 3 enlarge the box in 1)"
    )
    modified = (
        "Modified: cropped and scaled; grid lines, column tint and box are our annotations; "
        "cells are original pixels tiled on white."
    )
    width, gap_in, title_pt, label_pt, credit_pt = 10.0, 0.15, 14, 12, 9
    aspects = [img.shape[1] / img.shape[0] for img, _ in panels]
    panel_h = (width - gap_in * (len(panels) + 1)) / sum(aspects)
    title_text, title_h = _wrap(title, width - 0.3, title_pt)
    _, credit_h = _wrap(f"{CREDIT} {modified}", width - 0.2, credit_pt)
    top = title_h + 0.2 + label_pt * 1.6 / 72
    bottom = credit_h + 0.12
    height = panel_h + top + bottom
    fig = plt.figure(figsize=(width, height), dpi=200)
    fig.text(0.5, 1 - 0.08 / height, title_text, fontsize=title_pt, ha="center", va="top")
    _credit(fig, modified, credit_pt)
    x = gap_in
    for (img, label), aspect in zip(panels, aspects, strict=True):
        ax = fig.add_axes((x / width, bottom / height, aspect * panel_h / width, panel_h / height))
        ax.imshow(_rgb(img))
        ax.set_axis_off()
        ax.set_title(label, fontsize=label_pt, loc="left", pad=4)
        x += aspect * panel_h + gap_in
    p = fig_dir / "00_overview.jpg"
    fig.savefig(p, pil_kwargs={"quality": 88})
    plt.close(fig)
    return p


def local_figures(out: Path, alignment: list[dict], folios: int) -> None:
    """SwedPop-derived linkage coverage (local only)."""
    d = out / "figures" / "local"
    d.mkdir(parents=True, exist_ok=True)
    statuses = ("geometrically_verified", "register_linked", "ambiguous", "unmatched", "rejected")
    colors = ("#2a9d3a", "#7fbf7f", "#f39c12", "#7f8c8d", "#c0392b")
    pages = list(range(0, folios + 1))
    fig, ax = plt.subplots(figsize=(7, 3), dpi=200)
    bottom = np.zeros(len(pages))
    for s, c in zip(statuses, colors, strict=True):
        n = [
            sum(
                1
                for a in alignment
                if a["original_page_number"] == p and a["validation_status"] == s
            )
            for p in pages
        ]
        ax.bar(pages, n, bottom=bottom, color=c, label=s)
        bottom += n
    ax.set_xlabel("ROTEMAN_ID page (0 = not a scanned folio)")
    ax.set_ylabel("SwedPop records")
    ax.legend(fontsize=6, ncol=3)
    ax.set_title("Register linkage by page (LOCAL: SwedPop-derived)", fontsize=10)
    fig.tight_layout()
    fig.savefig(d / "linkage_by_page.png")
    plt.close(fig)


def provenance(root: Path, config: Path) -> dict:
    """Code and config hashes plus git state, so a run on an uncommitted tree is traceable."""
    import hashlib
    import subprocess

    def sha(p: Path) -> str:
        return hashlib.sha256(p.read_bytes()).hexdigest()[:16]

    here = Path(__file__).resolve().parent
    git = ["git", "-C", str(root)]
    head = subprocess.run(
        [*git, "rev-parse", "--short", "HEAD"], capture_output=True, text=True
    ).stdout.strip()
    dirty = bool(
        subprocess.run(
            [*git, "status", "--porcelain"], capture_output=True, text=True
        ).stdout.strip()
    )
    return {
        "git_head": head,
        "dirty": dirty,
        "sha256_16": {
            f.name: sha(f) for f in (here / "ledger_table.py", here / "ledger_pilot.py", config)
        },
        "opencv": cv2.__version__,
    }


def run(config: Path, root: Path, raw: Path | None, figure_folio: int) -> dict:
    cfg = load_config(config)
    out = root / cfg["out"]["dir"]
    out.mkdir(parents=True, exist_ok=True)
    pages, cells = process(cfg, root, out)
    (out / "pages.json").write_text(json.dumps(pages, indent=1), encoding="utf-8", newline="\n")
    write_csv(out / "cells.csv", cells)
    summary: dict = {
        "provenance": provenance(root, config),
        "pages_processed": sum(p.get("processed", False) for p in pages),
        "pages": len(pages),
        "cells": len(cells),
        "cells_by_status": dict(Counter(c["geometric_status"] for c in cells)),
        "cells_by_split_status": {
            s: dict(Counter(c["geometric_status"] for c in cells if c["split"] == s))
            for s in ("development", "evaluation")
        },
        "row_boundaries_measured": sum(p.get("rows_measured", 0) for p in pages),
        "row_boundaries_expected": 28 * len(pages),
        "columns_found": sum(p.get("columns_found", 0) for p in pages),
        "columns_expected": len(lt.COLUMN_TEMPLATE) * len(pages),
        "cells_with_ink": sum("empty" not in c["quality_flags"].split(";") for c in cells),
        "cell_flags": dict(
            Counter(
                f
                for c in cells
                for f in c["quality_flags"].split(";")
                if f and not f.startswith(("boundary_", "row_height", "column_"))
            )
        ),
    }
    annotation_path = root / "configs" / "annotations" / "ledger-07393-geometry.json"
    if annotation_path.exists():
        summary["evaluation"] = evaluate(
            pages, json.loads(annotation_path.read_text(encoding="utf-8"))
        )
    (out / "evaluation.json").write_text(
        json.dumps(summary, indent=1), encoding="utf-8", newline="\n"
    )
    summary["public_figures"] = [
        p.relative_to(out).as_posix()
        for p in public_figures(cfg, root, out, pages, cells, figure_folio)
    ]
    if raw is not None and (raw / "rotemanid.csv").exists():
        records = ledger_records(raw, cfg["document"]["ledger"])
        alignment, orphans = align(cells, records, cfg["document"]["folios"])
        write_csv(out / "alignment.csv", alignment)
        write_csv(out / "unmatched_cells.csv", orphans)
        review_sheet(out, alignment)
        local_figures(out, alignment, cfg["document"]["folios"])
        linkage = {
            "records": len(alignment),
            "by_validation_status": dict(Counter(a["validation_status"] for a in alignment)),
            "by_register_status": dict(Counter(a["register_status"] for a in alignment)),
            "reasons": dict(Counter(r for a in alignment for r in a["reasons"].split(";") if r)),
            "cells_with_ink_without_record": len(orphans),
            "estimated_or_missing_birth_dates": sum(
                1 for a in alignment if "Exact" not in a["reference_quality"]
            ),
        }
        (out / "linkage.json").write_text(
            json.dumps(linkage, indent=1), encoding="utf-8", newline="\n"
        )
        summary["linkage_written_locally"] = True
    return summary


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Sprint 1.4 ledger table extraction pilot.")
    ap.add_argument("--config", type=Path, default=Path("configs/ledger_07393.toml"))
    ap.add_argument("--root", type=Path, default=Path())
    ap.add_argument(
        "--raw", type=Path, default=Path("data/raw"), help="SwedPop export (optional; local only)"
    )
    ap.add_argument("--figure-folio", type=int, default=5)
    a = ap.parse_args(argv)
    summary = run(a.config, a.root, a.raw, a.figure_folio)
    print(json.dumps({k: v for k, v in summary.items() if k != "evaluation"}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
