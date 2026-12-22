"""Sprint 1.5 experiments on ledger 07393: resolution, strike-throughs, v1/v2/v3 comparison.

Everything here measures geometry on the CC BY scans; no SwedPop data is read. Outputs go to
the gitignored `data/rotemansarkivet/study/`. All 15 folios of the ledger were inspected in
Sprint 1.4, so every number is a development result, not held-out performance.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import time
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, JpegImagePlugin

from swedish_htr import ledger_pilot as lp
from swedish_htr import ledger_table as lt

# IJG (libjpeg) base luminance table in zig-zag order, for a quality estimate.
_IJG_LUMA = (
    16, 11, 12, 14, 12, 10, 16, 14, 13, 14, 18, 17, 16, 19, 24, 40, 26, 24, 22, 22, 24, 49, 35,
    37, 29, 40, 58, 51, 61, 60, 57, 51, 56, 55, 64, 72, 92, 78, 64, 68, 87, 69, 55, 56, 80, 109,
    81, 87, 95, 98, 103, 104, 103, 62, 77, 113, 121, 112, 100, 120, 92, 101, 103, 99,
)  # fmt: skip


def jpeg_facts(data: bytes) -> dict:
    """Format facts of one embedded JPEG, read from its headers (no re-encoding)."""
    im = Image.open(io.BytesIO(data))
    luma = list(im.quantization[0])
    scale = 100 * sum(luma) / sum(_IJG_LUMA)  # IJG: scale = 5000/q (q<50), 200-2q (q>=50)
    quality = (200 - scale) / 2 if scale <= 100 else 5000 / scale
    sampling = {0: "4:4:4", 1: "4:2:2", 2: "4:2:0"}.get(JpegImagePlugin.get_sampling(im), "unknown")
    w, h = im.size
    return {
        "width": w,
        "height": h,
        "mode": im.mode,
        "bytes": len(data),
        "bits_per_pixel": round(8 * len(data) / (w * h), 3),
        "chroma_subsampling": sampling,
        "progressive": bool(im.info.get("progressive")),
        "luma_quant_mean": round(float(np.mean(luma)), 2),
        "ijg_equivalent_quality": round(quality),
    }


def _psnr(a: np.ndarray, b: np.ndarray) -> float:
    mse = float(np.mean((a.astype(np.float64) - b.astype(np.float64)) ** 2))
    return float("inf") if mse == 0 else round(10 * np.log10(255**2 / mse), 2)


def _row_positions(grid: lt.Grid, x: float = 30.0) -> np.ndarray:
    return np.array([r.at(x) for r in grid.rows])


def _page_record(folio: int, grid: lt.Grid) -> dict:
    return {
        "folio": folio,
        "processed": True,
        "grid": {
            "rows": [[r.a, r.b, r.measured] for r in grid.rows],
            "columns": [[c.a, c.b, c.measured, c.residual] for c in grid.columns],
        },
    }


def resolution_study(
    cfg: dict, root: Path, annotation: dict, dpis: tuple[int, ...], out: Path
) -> dict:
    """Embedded image facts, pdfium renders at several dpi, and the v2 detector on each.

    The detector's constants are in native pixels, so every render is resampled to the native
    grid (INTER_AREA) before detection: this measures what the render path adds or loses."""
    import pypdfium2 as pdfium  # dev dependency: only this study renders pages

    doc = cfg["document"]
    pdf_path = root / doc["pdf"]
    jpegs = lt.extract_pages(pdf_path)
    pdf = pdfium.PdfDocument(str(pdf_path))
    result: dict = {"pages": {}, "by_dpi": {}}
    native_rows: dict[int, np.ndarray] = {}
    for folio in range(1, doc["folios"] + 1):
        idx = folio + doc["first_folio_pdf_page"] - 2
        facts = jpeg_facts(jpegs[idx])
        width_pt, height_pt = pdf[idx].get_size()
        facts["page_box_in"] = [round(width_pt / 72, 2), round(height_pt / 72, 2)]
        facts["ppi_relative_to_page_box"] = round(facts["width"] / (width_pt / 72), 1)
        native = lt.decode(jpegs[idx])
        image_obj = next(
            o for o in pdf[idx].get_objects() if o.type == pdfium.raw.FPDF_PAGEOBJ_IMAGE
        )
        direct = image_obj.get_bitmap().to_numpy()[..., :3]
        facts["pdfium_image_object_equals_opencv_decode"] = bool(
            direct.shape == native.shape and not np.any(direct != native)
        )
        render = pdf[idx].render(scale=100 / 72).to_numpy()
        facts["render_100dpi_size"] = [render.shape[1], render.shape[0]]
        result["pages"][folio] = facts
        native_rows[folio] = _row_positions(lt.detect_grid(native))
    for dpi in dpis:
        stats: dict = {
            "render_s": [],
            "bitmap_mb": [],
            "psnr_roundtrip_db": [],
            "max_abs_diff_at_native": [],
            "row_shift_vs_embedded_px": [],
            "pages_failed": [],
        }
        pages = []
        for folio in range(1, doc["folios"] + 1):
            idx = folio + doc["first_folio_pdf_page"] - 2
            native = lt.decode(jpegs[idx])
            t0 = time.perf_counter()
            bitmap = pdf[idx].render(scale=dpi / 72)
            rendered = bitmap.to_numpy()[..., :3].copy()
            stats["render_s"].append(time.perf_counter() - t0)
            stats["bitmap_mb"].append(rendered.nbytes / 1e6)
            back = cv2.resize(
                rendered,
                (native.shape[1], native.shape[0]),
                interpolation=cv2.INTER_AREA if dpi >= 100 else cv2.INTER_CUBIC,
            )
            stats["psnr_roundtrip_db"].append(_psnr(back, native))
            stats["max_abs_diff_at_native"].append(
                int(np.abs(back.astype(int) - native.astype(int)).max())
            )
            try:
                grid = lt.detect_grid(back)
            except lt.LedgerTableError as e:
                stats["pages_failed"].append([folio, str(e)])
                continue
            stats["row_shift_vs_embedded_px"].append(
                float(np.abs(_row_positions(grid) - native_rows[folio]).max())
            )
            pages.append(_page_record(folio, grid))
        ev = lp.evaluate(pages, annotation)
        cell_px = (48 * dpi / 100, 46 * dpi / 100)
        result["by_dpi"][dpi] = {
            "render_s_mean": round(float(np.mean(stats["render_s"])), 2),
            "bitmap_mb_mean": round(float(np.mean(stats["bitmap_mb"])), 1),
            "psnr_roundtrip_db_min": min(stats["psnr_roundtrip_db"]),
            "psnr_roundtrip_db_median": float(np.median(stats["psnr_roundtrip_db"])),
            "row_shift_vs_embedded_px_max": round(max(stats["row_shift_vs_embedded_px"]), 1)
            if stats["row_shift_vs_embedded_px"]
            else None,
            "pages_failed": stats["pages_failed"],
            "rows_correctly_indexed": ev["rows_correctly_indexed"],
            "rows_annotated": ev["rows_annotated"],
            "column_border_abs_error_px": ev.get("column_border_abs_error_px"),
            "birth_year_cell_px_approx": [round(v) for v in cell_px],
        }
        print(f"dpi {dpi}: {result['by_dpi'][dpi]}")
    _resolution_figure(pdf, jpegs, cfg, out)
    return result


def _resolution_figure(pdf: object, jpegs: list[bytes], cfg: dict, out: Path) -> None:
    """One birth-year cell (folio 5, rows 3-4) from the embedded JPEG and from renders."""
    import matplotlib.pyplot as plt

    doc = cfg["document"]
    idx = 5 + doc["first_folio_pdf_page"] - 2
    native = lt.decode(jpegs[idx])
    grid = lt.detect_grid(native)
    quad = np.vstack([lt.cell_quad(grid, 3, 2, 5)[:2], lt.cell_quad(grid, 4, 2, 5)[2:]])
    x0, y0 = quad.min(0) - 6
    x1, y1 = quad.max(0) + 14
    panels = [("embedded JPEG (native, 100 ppi)", native[int(y0) : int(y1), int(x0) : int(x1)])]
    for dpi in (50, 150, 300):
        s = dpi / 100
        r = pdf[idx].render(scale=dpi / 72).to_numpy()[..., :3]
        panels.append(
            (f"pdfium render, {dpi} dpi", r[int(y0 * s) : int(y1 * s), int(x0 * s) : int(x1 * s)])
        )
    fig, axes = plt.subplots(1, 4, figsize=(10, 2.9), dpi=200)
    for ax, (label, img) in zip(axes, panels, strict=True):
        ax.imshow(cv2.cvtColor(img, cv2.COLOR_BGR2RGB), interpolation="nearest")
        ax.set_title(f"{label}\n{img.shape[1]} x {img.shape[0]} px", fontsize=9)
        ax.set_axis_off()
    fig.suptitle(
        "Folio 5, rows 3-4, columns 3-5: higher-dpi renders interpolate the same pixels",
        fontsize=11,
    )
    credit = lp._credit(
        fig, "Modified: cropped; renders by pdfium from the same PDF; nearest-neighbour display."
    )
    fig.tight_layout(rect=(0, credit / fig.get_figheight(), 1, 0.93))
    fig.savefig(
        out / "figures" / "public" / "resolution_comparison.jpg", pil_kwargs={"quality": 88}
    )
    plt.close(fig)


RUNS = {  # frozen v1 outputs (Sprint 1.4, held out at the time), v2 and v3 runs
    "v1": "data/rotemansarkivet/v1-heldout",
    "v2": "data/rotemansarkivet/extraction",
    "v3": "data/rotemansarkivet/extraction-v3",
}
WRONG_PX = 4.0  # a boundary farther than this from the reference ruling is wrong


def _load_run(root: Path, name: str) -> tuple[dict[int, dict], list[dict]]:
    run = root / RUNS[name]
    pages = json.loads((run / "pages.json").read_text(encoding="utf-8"))
    with (run / "cells.csv").open(encoding="utf-8") as f:
        cells = list(csv.DictReader(f))
    return {p["folio"]: p for p in pages}, cells


def _rows(page: dict) -> list[lt.Line]:
    return [lt.Line(a, b, m) for a, b, m in page["grid"]["rows"]]


def boundary_errors(pages: dict[int, dict], rulings: dict) -> list[dict]:
    """Signed error (detected minus reference) of every referenced boundary at x_ref."""
    out = []
    for folio_s, ref in rulings["folios"].items():
        page = pages.get(int(folio_s))
        for k, y in enumerate(ref["b"]):
            if y is None:
                continue
            rec = {"folio": int(folio_s), "k": k, "use": ref["use"].split(" ")[0], "ref": y}
            if page and page.get("processed"):
                rec["error"] = _rows(page)[k].at(ref["x_ref"]) - y
            out.append(rec)
    return out


def cell_interval_errors(pages: dict[int, dict], cells: list[dict], rulings: dict) -> list[dict]:
    """Per cell with both boundaries referenced: row-interval IoU at x_ref, the larger
    boundary error, and the cell's status and confidence."""
    by_key = {(int(c["original_page_number"]), int(c["printed_row_number"])): c for c in cells}
    out = []
    for folio_s, ref in rulings["folios"].items():
        folio = int(folio_s)
        page = pages.get(folio)
        if not page or not page.get("processed"):
            continue
        rows = _rows(page)
        for r in range(1, lt.ROWS + 1):
            top, bottom = ref["b"][r - 1], ref["b"][r]
            cell = by_key.get((folio, r))
            if top is None or bottom is None or cell is None:
                continue
            t, b = rows[r - 1].at(ref["x_ref"]), rows[r].at(ref["x_ref"])
            inter = max(0.0, min(b, bottom) - max(t, top))
            union = max(b, bottom) - min(t, top)
            out.append(
                {
                    "folio": folio,
                    "row": r,
                    "use": ref["use"].split(" ")[0],
                    "iou": inter / union,
                    "max_error": max(abs(t - top), abs(b - bottom)),
                    "status": cell["geometric_status"],
                    "confidence": float(cell["geometric_confidence"]),
                    "flags": cell["quality_flags"],
                    "content": cell.get("content_flags", ""),
                    "ink": "empty" not in cell["quality_flags"].split(";"),
                    "indexed": t < (top + bottom) / 2 < b,
                }
            )
    return out


def _summary(errors: list[float]) -> dict:
    e = np.abs(np.array(errors))
    return {
        "n": int(e.size),
        "mean_px": round(float(e.mean()), 2),
        "median_px": round(float(np.median(e)), 2),
        "max_px": round(float(e.max()), 1),
        "over_4px": int((e > WRONG_PX).sum()),
        "over_10px": int((e > 10).sum()),
    }


def strike_detectors(cfg: dict, root: Path, rulings: dict) -> dict:
    """Features that may reveal a v2 boundary placed on a handwritten stroke, scored against
    the ruling reference. A detector fires per boundary; 'wrong' means > WRONG_PX."""
    doc = cfg["document"]
    jpegs = lt.extract_pages(root / doc["pdf"])
    v2_pages, _ = _load_run(root, "v2")
    records = []
    for folio_s, ref in rulings["folios"].items():
        folio = int(folio_s)
        image = lt.decode(jpegs[folio + doc["first_folio_pdf_page"] - 2])
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        binary = lt.binarize(gray)
        h, v = lt.line_masks(binary)
        columns, _ = lt.detect_columns(v, 300, min(gray.shape[0] - 20, 1350))
        page = v2_pages[folio]
        rows = _rows(page)
        seams = [s[0] for s in page["seams"]]
        band_c = lt._band_c(h, columns, seams)
        bands = [
            lt._row_profile(h, columns, 1, 2, slice(0, gray.shape[0])),
            lt._row_profile(h, columns, 4, 7, slice(0, gray.shape[0])),
        ]
        combined = np.clip(np.mean([b[0] for b in [*bands, band_c]], axis=0), 0, 1)
        b0, pitch = lt._header(np.clip((bands[0][0] + bands[1][0]) / 2, 0, 1), gray.shape[0])
        numbers, strength = lt.row_number_centres(binary, columns[0], b0, pitch)
        delta = lt.number_offset(combined, numbers[strength >= lt.NUMBER_MIN_STRENGTH])
        slope_page = float(np.median([r.b for r in rows]))
        for k, y in enumerate(ref["b"]):
            if y is None or k == 0:
                continue
            row = rows[k]
            xc = band_c[1]
            yc = lt._refine(band_c[0], row.at(xc), 3, 0.25)
            x_mid = (bands[0][1] + bands[1][1]) / 2
            records.append(
                {
                    "folio": folio,
                    "use": ref["use"].split(" ")[0],
                    "wrong": abs(row.at(ref["x_ref"]) - y) > WRONG_PX,
                    "slope_deviation": abs(row.b - slope_page) > 0.006,
                    "no_column8_ruling": yc is None,
                    "column8_disagreement": yc is not None and abs(yc - row.at(xc)) > 3,
                    "anchor_disagreement": delta is not None
                    and abs(row.at(x_mid) - (numbers[k - 1] + delta)) > lt.ANCHOR_DISAGREEMENT_PX,
                }
            )
    result: dict = {}
    names = ["slope_deviation", "no_column8_ruling", "column8_disagreement", "anchor_disagreement"]
    for name in [*names, "any"]:
        for use in ("development", "evaluation"):
            sub = [r for r in records if r["use"] == use]
            fired = [any(r[n] for n in names) if name == "any" else r[name] for r in sub]
            tp = sum(f and r["wrong"] for f, r in zip(fired, sub, strict=True))
            fp = sum(f and not r["wrong"] for f, r in zip(fired, sub, strict=True))
            fn = sum((not f) and r["wrong"] for f, r in zip(fired, sub, strict=True))
            result.setdefault(name, {})[use] = {
                "boundaries": len(sub),
                "wrong": tp + fn,
                "fired": tp + fp,
                "true_positive": tp,
                "precision": round(tp / (tp + fp), 2) if tp + fp else None,
                "recall": round(tp / (tp + fn), 2) if tp + fn else None,
            }
    return result


def comparison(cfg: dict, root: Path, annotation: dict, rulings: dict) -> dict:
    """v1 / v2 / v3 on the same references; only directly comparable metrics."""
    out: dict = {}
    for name in RUNS:
        pages, cells = _load_run(root, name)
        ev = lp.evaluate(list(pages.values()), annotation)
        errs = boundary_errors(pages, rulings)
        cells_ref = cell_interval_errors(pages, cells, rulings)
        res: dict = {
            "pages_processed": sum(p.get("processed", False) for p in pages.values()),
            "cells": len(cells),
            "cells_consistent": sum(c["geometric_status"] == "verified" for c in cells),
            "numbers_reference": {
                "rows_correctly_indexed": ev["rows_correctly_indexed"],
                "rows_nearest_boundary_correct": ev["rows_nearest_boundary_correct_posthoc"],
                "rows_annotated": ev["rows_annotated"],
                "column_border_abs_error_px": ev.get("column_border_abs_error_px"),
            },
        }
        for use in ("development", "evaluation"):
            e = [r["error"] for r in errs if r["use"] == use and "error" in r]
            c = [r for r in cells_ref if r["use"] == use]
            wrong = [r for r in c if r["max_error"] > WRONG_PX]
            accepted = [r for r in c if r["status"] == "verified"]
            res[f"rulings_{use}"] = {
                "boundaries": _summary(e) if e else None,
                "cells": len(c),
                "row_interval_iou_mean": round(float(np.mean([r["iou"] for r in c])), 3)
                if c
                else None,
                "rows_indexed": sum(r["indexed"] for r in c),
                "cells_wrong": len(wrong),
                "wrong_cells_flagged_uncertain": sum(r["status"] != "verified" for r in wrong),
                "accepted": len(accepted),
                "accepted_but_wrong": sum(r["max_error"] > WRONG_PX for r in accepted),
            }
        out[name] = res
    return out


def coverage_vs_quality(root: Path, rulings: dict) -> dict:
    """Candidate crops left after each filter, and false acceptance on the reference folios
    as the confidence threshold rises."""
    curves: dict = {}
    for name in ("v2", "v3"):
        pages, cells = _load_run(root, name)
        ref = cell_interval_errors(pages, cells, rulings)
        curve = []
        for t in np.round(np.arange(0.0, 1.01, 0.1), 1):
            kept = [r for r in ref if r["confidence"] >= t]
            curve.append(
                {
                    "threshold": float(t),
                    "kept": len(kept),
                    "of": len(ref),
                    "wrong_kept": sum(r["max_error"] > WRONG_PX for r in kept),
                    "all_cells_kept": sum(float(c["geometric_confidence"]) >= t for c in cells),
                }
            )
        curves[name] = curve
    _, cells = _load_run(root, "v3")
    steps = [("all cells", lambda c: True)]
    steps.append(("geometry consistent", lambda c: c["geometric_status"] == "verified"))
    steps.append(("with ink", lambda c: "empty" not in c["quality_flags"].split(";")))
    steps.append(
        ("no possible second entry", lambda c: "possible_second_entry" not in c["content_flags"])
    )
    steps.append(("not truncated", lambda c: "truncated" not in c["content_flags"]))
    steps.append(
        ("no strike line in the row", lambda c: "struck_through_line" not in c["quality_flags"])
    )
    funnel, keep = [], cells
    for label, test in steps:
        keep = [c for c in keep if test(c)]
        funnel.append({"filter": label, "cells": len(keep)})
    return {"confidence_curves": curves, "v3_candidate_funnel": funnel}


def timing(cfg: dict, root: Path) -> dict:
    doc = cfg["document"]
    jpegs = lt.extract_pages(root / doc["pdf"])
    out = {}
    for name in ("v2", "v3"):
        ts = []
        for folio in range(1, doc["folios"] + 1):
            image = lt.decode(jpegs[folio + doc["first_folio_pdf_page"] - 2])
            t0 = time.perf_counter()
            if name == "v2":
                grid = lt.detect_grid(image)
                lt.score_cells(image, grid, *lt.BIRTH_YEAR_COLUMN)
            else:
                grid, _ = lt.detect_grid_v3(image, [s[0] for s in lt.seam_offsets(image)])
                lt.score_cells_v3(image, grid, *lt.BIRTH_YEAR_COLUMN)
            ts.append(time.perf_counter() - t0)
        out[name] = {"mean_s_per_page": round(float(np.mean(ts)), 2), "max_s": round(max(ts), 2)}
    return out


def _save(fig: object, out: Path, name: str) -> Path:
    import matplotlib.pyplot as plt

    p = out / "figures" / "public" / name
    fig.savefig(p, **({"pil_kwargs": {"quality": 88}} if name.endswith(".jpg") else {}))
    plt.close(fig)
    return p


def _overlay(image: np.ndarray, rows: list[lt.Line], color: tuple[int, int, int]) -> np.ndarray:
    img = image.copy()
    for r in rows:
        cv2.line(img, (0, round(r.at(0))), (img.shape[1], round(r.at(img.shape[1]))), color, 1)
    return img


def figures(cfg: dict, root: Path, out: Path, rulings: dict, compare: dict) -> list[Path]:
    """Publication-safe Sprint 1.5 figures: CC BY scans, our geometry, pipeline counts."""
    import matplotlib.pyplot as plt

    doc = cfg["document"]
    jpegs = lt.extract_pages(root / doc["pdf"])
    runs = {name: _load_run(root, name) for name in ("v2", "v3")}

    def image(folio: int) -> np.ndarray:
        return lt.decode(jpegs[folio + doc["first_folio_pdf_page"] - 2])

    def detail(folio: int, rows: tuple[int, int], name: str) -> np.ndarray:
        page = runs[name][0][folio]
        lines = _rows(page)
        cols = page["grid"]["columns"]
        x0, x1 = int(cols[3][0]) - 40, int(cols[7][0]) + 170
        y0, y1 = int(lines[rows[0]].at(x0)) - 12, int(lines[rows[1]].at(x0)) + 16
        color = (0, 0, 230) if name == "v2" else (0, 150, 0)
        return _overlay(image(folio), lines, color)[y0:y1, x0:x1]

    paths = []
    # 1. strike-throughs: v2 versus v3 on two folios
    cases = [
        (10, (2, 9), "dotted rulings below solid strike-throughs"),
        (2, (20, 27), "faint rulings, every entry struck"),
    ]
    fig, axes = plt.subplots(2, 2, figsize=(7.4, 8.2), dpi=200)
    for (folio, rows, what), ax_row in zip(cases, axes, strict=True):
        for name, ax in zip(("v2", "v3"), ax_row, strict=True):
            ax.imshow(cv2.cvtColor(detail(folio, rows, name), cv2.COLOR_BGR2RGB))
            ax.set_title(
                f"folio {folio}, B{rows[0]}-B{rows[1]}, {name}\n{what}", fontsize=9, loc="left"
            )
            ax.set_axis_off()
    fig.suptitle(
        "Row boundaries on struck-through rows: v2 (red) and v3 (green), columns 4-8", fontsize=11
    )
    c = lp._credit(fig, "Modified: cropped, scaled; lines are our detected row boundaries.")
    fig.tight_layout(rect=(0, c / fig.get_figheight(), 1, 0.95), h_pad=2.5)
    paths.append(_save(fig, out, "strike_before_after.jpg"))

    # 2. confidence versus geometric error, 3. coverage versus filtering
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.6), dpi=200, sharey=True)
    for name, ax in zip(("v2", "v3"), axes, strict=True):
        ref = cell_interval_errors(*runs[name], rulings)
        for use, marker in (("development", "o"), ("evaluation", "s")):
            sub = [r for r in ref if r["use"] == use]
            ax.scatter(
                [r["confidence"] for r in sub],
                [r["max_error"] for r in sub],
                s=12,
                marker=marker,
                alpha=0.6,
                label=f"{use} folios",
            )
        ax.axhline(WRONG_PX, color="0.4", lw=0.8, ls="--")
        ax.axvline(0.8, color="0.4", lw=0.8, ls=":")
        ax.set_title(f"{name}: {len(ref)} cells with referenced boundaries", fontsize=9)
        ax.set_xlabel("geometric confidence (>= 0.8 accepted)")
    axes[0].set_ylabel("larger boundary error (px)")
    axes[0].legend(fontsize=7)
    fig.suptitle("Confidence versus geometric error on the ruling-reference folios", fontsize=11)
    c = lp._credit(fig, "Errors against our ruling annotation; no register data.")
    fig.tight_layout(rect=(0, c / fig.get_figheight(), 1, 0.93))
    paths.append(_save(fig, out, "confidence_vs_error.png"))

    cq = compare["coverage_vs_quality"]
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.6), dpi=200)
    for name in ("v2", "v3"):
        curve = cq["confidence_curves"][name]
        axes[0].plot(
            [p["kept"] / p["of"] for p in curve],
            [p["wrong_kept"] / max(1, p["kept"]) for p in curve],
            marker="o",
            ms=3,
            label=name,
        )
    axes[0].set_xlabel("share of referenced cells kept")
    axes[0].set_ylabel("share of kept cells with error > 4 px")
    axes[0].set_title("Confidence threshold 0-1", fontsize=9)
    axes[0].legend(fontsize=8)
    funnel = cq["v3_candidate_funnel"]
    axes[1].barh(
        [f["filter"] for f in funnel][::-1], [f["cells"] for f in funnel][::-1], color="#4c72b0"
    )
    for y, f in enumerate(funnel[::-1]):
        axes[1].text(f["cells"] + 4, y, str(f["cells"]), va="center", fontsize=8)
    axes[1].set_title("v3 candidate crops after cumulative filters (all 15 folios)", fontsize=9)
    axes[1].set_xlim(0, 470)
    axes[1].tick_params(labelsize=8)
    fig.suptitle("Coverage versus quality filtering", fontsize=11)
    c = lp._credit(fig, "Counts measured by our pipeline; no register data.")
    fig.tight_layout(rect=(0, c / fig.get_figheight(), 1, 0.93))
    paths.append(_save(fig, out, "coverage_vs_filtering.png"))

    # 4. accepted and rejected crops, 5. possible second entries
    _, cells = runs["v3"]
    rng = np.random.default_rng(20261223)
    groups = {
        "geometry consistent": [
            c
            for c in cells
            if c["geometric_status"] == "verified" and "empty" not in c["quality_flags"]
        ],
        "geometry uncertain": [c for c in cells if c["geometric_status"] == "uncertain"],
        "possible second entry": [
            c for c in cells if "possible_second_entry" in c["content_flags"]
        ],
        "truncated": [c for c in cells if "truncated_bottom" in c["content_flags"]],
    }
    fig, axes = plt.subplots(4, 8, figsize=(9, 4.6), dpi=200)
    for (label, group), ax_row in zip(groups.items(), axes, strict=True):
        picks = rng.choice(len(group), size=min(8, len(group)), replace=False)
        for ax in ax_row:
            ax.set_axis_off()
        for ax, i in zip(ax_row, picks, strict=False):
            c = group[int(i)]
            ax.imshow(
                cv2.cvtColor(
                    cv2.imread(str(root / RUNS["v3"] / c["original_crop"])), cv2.COLOR_BGR2RGB
                )
            )
            ax.set_title(f"f{c['original_page_number']} r{c['printed_row_number']}", fontsize=6)
        ax_row[0].text(
            -0.1, 0.5, label, transform=ax_row[0].transAxes, fontsize=7, ha="right", va="center"
        )
    fig.suptitle(
        "v3 birth-year crops by status and content flag (random picks, seed 20261223)", fontsize=10
    )
    c = lp._credit(fig, "Modified: cropped to our detected cells (original pixels), scaled.")
    fig.tight_layout(rect=(0.12, c / fig.get_figheight(), 1, 0.92))
    paths.append(_save(fig, out, "accepted_rejected_crops.jpg"))

    ranked = sorted(
        groups["possible second entry"], key=lambda c: -float(c["second_entry_coverage"])
    )
    # highest, two quantiles and the weakest flagged cell: the range the flag covers
    flagged = [ranked[round(q * (len(ranked) - 1))] for q in (0, 1 / 3, 2 / 3, 1)]
    fig, axes = plt.subplots(1, 4, figsize=(9, 2.6), dpi=200)
    for ax, c in zip(axes, flagged, strict=False):
        folio, row = int(c["original_page_number"]), int(c["printed_row_number"])
        page = runs["v3"][0][folio]
        lines = _rows(page)
        cols = page["grid"]["columns"]
        x0, x1 = int(cols[3][0]) - 10, int(cols[6][0]) + 10
        img = image(folio).copy()
        lo = lines[row]
        for dy in lt.SECOND_ENTRY_ZONE:
            cv2.line(
                img, (x0, round(lo.at(x0) + dy)), (x1, round(lo.at(x1) + dy)), (0, 140, 255), 1
            )
        y0, y1 = int(lines[row - 1].at(x0)) - 4, int(lo.at(x0)) + 30
        ax.imshow(cv2.cvtColor(img[y0:y1, x0:x1], cv2.COLOR_BGR2RGB))
        ax.set_title(
            f"folio {folio}, row {row}: coverage {float(c['second_entry_coverage']):.3f}",
            fontsize=8,
        )
        ax.set_axis_off()
    fig.suptitle(
        "Image-based flag 'possible second entry': ink in the zone below the lower ruling (orange)",
        fontsize=10,
    )
    c = lp._credit(
        fig, "Modified: cropped to columns 4-6, scaled; orange lines are our search zone."
    )
    fig.tight_layout(rect=(0, c / fig.get_figheight(), 1, 0.88))
    paths.append(_save(fig, out, "multi_person_rows.jpg"))
    return paths


def second_entry_vs_register(root: Path) -> dict:
    """RESTRICTED (SwedPop-derived, local only): the image flag 'possible_second_entry' on row
    r against the register, where a second record linked to row r is the reference for 'row r
    holds two persons'. Aggregate counts only."""
    _, cells = _load_run(root, "v3")
    with (root / RUNS["v3"] / "alignment.csv").open(encoding="utf-8") as f:
        per_cell = Counter(a["cell_id"] for a in csv.DictReader(f) if a["cell_id"])
    flagged = {c["cell_id"] for c in cells if "possible_second_entry" in c["content_flags"]}
    multi = {cid for cid, n in per_cell.items() if n > 1}
    linked = set(per_cell)
    hit = len(flagged & multi)
    return {
        "restricted": "SwedPop-derived aggregate; keep local pending publication review",
        "cells_with_register_link": len(linked),
        "register_multi_person_rows": len(multi),
        "flagged_rows": len(flagged),
        "flagged_and_register_multi": hit,
        "recall": round(hit / len(multi), 3) if multi else None,
        "flagged_among_linked": len(flagged & linked),
        "precision_among_linked": round(hit / len(flagged & linked), 3)
        if flagged & linked
        else None,
        "note": "a flag on a row without a second record may still be a real second person "
        "who was not linked, a descender or a strike stroke",
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Sprint 1.5 ledger studies (geometry only).")
    ap.add_argument("--config", type=Path, default=Path("configs/ledger_07393.toml"))
    ap.add_argument("--root", type=Path, default=Path())
    ap.add_argument("--out", type=Path, default=Path("data/rotemansarkivet/study"))
    ap.add_argument("study", choices=["resolution", "compare", "figures", "local"])
    a = ap.parse_args(argv)
    cfg = lp.load_config(a.config)
    annotation = json.loads(
        (a.root / "configs/annotations/ledger-07393-geometry.json").read_text(encoding="utf-8")
    )
    (a.out / "figures" / "public").mkdir(parents=True, exist_ok=True)
    rulings = json.loads(
        (a.root / "configs/annotations/ledger-07393-rulings.json").read_text(encoding="utf-8")
    )
    if a.study == "local":
        local = a.out / "local"
        local.mkdir(exist_ok=True)
        (local / "second_entry_vs_register.json").write_text(
            json.dumps(second_entry_vs_register(a.root), indent=1) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        return 0
    if a.study == "figures":
        compare = json.loads((a.out / "compare.json").read_text(encoding="utf-8"))
        res = {"figures": [p.as_posix() for p in figures(cfg, a.root, a.out, rulings, compare)]}
    elif a.study == "resolution":
        res = resolution_study(cfg, a.root, annotation, (50, 75, 100, 150, 200, 300), a.out)
    else:
        res = {
            "comparison": comparison(cfg, a.root, annotation, rulings),
            "strike_detectors_on_v2": strike_detectors(cfg, a.root, rulings),
            "coverage_vs_quality": coverage_vs_quality(a.root, rulings),
            "timing": timing(cfg, a.root),
        }
    (a.out / f"{a.study}.json").write_text(
        json.dumps(res, indent=1, default=lambda o: o.item()) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
