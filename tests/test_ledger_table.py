"""Sprint 1.4 table extraction on synthetic ledger pages (no archival images)."""

from __future__ import annotations

import json

import cv2
import numpy as np
import pytest
from PIL import Image

from swedish_htr import ledger_pilot as lp
from swedish_htr import ledger_table as lt

COL12 = 650
B0, B1, PITCH = 205, 263, 46
TRUE_ROWS = [B0] + [B1 + (k - 1) * PITCH for k in range(1, lt.ROWS + 1)]
TRUE_COLS = [COL12 + o for o in lt.COLUMN_TEMPLATE]
FILLED = {1, 2, 3, 7, 15, 26}
PAPER = (120, 170, 200)


def make_page(dotted: bool = False, angle: float = 0.0, erase: range = range(0)) -> np.ndarray:
    """A synthetic register spread: header rules, 41-column template (left strip), 27 rows,
    pen 'years' on the lower ruling of some rows, one strike-through."""
    img = np.full((1500, 1200, 3), PAPER, np.uint8)
    ink = (40, 40, 40)
    for y in (90, 111):
        cv2.line(img, (20, y), (1150, y), ink, 2)
    for k, y in enumerate(TRUE_ROWS):
        if k in erase:
            continue
        if dotted and k > 0:
            for x in range(20, 1150, 5):
                cv2.line(img, (x, y), (x + 1, y), ink, 1)
        else:
            cv2.line(img, (20, y), (1150, y), ink, 1)
    for x in TRUE_COLS:
        cv2.line(img, (x, 60), (x, 1490), ink, 2)
    for row in FILLED:
        x = TRUE_COLS[3] + 4
        cv2.putText(
            img,
            "1851",
            (x, TRUE_ROWS[row] - 4),
            cv2.FONT_HERSHEY_SCRIPT_SIMPLEX,
            0.6,
            (30, 30, 60),
            2,
        )
    y = TRUE_ROWS[7] - 15
    cv2.line(img, (TRUE_COLS[0] + 30, y), (TRUE_COLS[1] - 40, y + 2), ink, 2)  # strike-through
    if angle:
        rot = cv2.getRotationMatrix2D((600, 750), angle, 1.0)
        img = cv2.warpAffine(img, rot, (1200, 1500), borderValue=PAPER)
    return img


def expected(angle: float, x: float, y: float) -> tuple[float, float]:
    rot = cv2.getRotationMatrix2D((600, 750), angle, 1.0)
    return tuple(rot @ np.array([x, y, 1.0]))


@pytest.mark.parametrize(
    ("dotted", "angle"), [(False, 0.0), (True, 0.0), (False, 0.4), (True, -0.3)]
)
def test_grid_recovers_rows_and_columns(dotted, angle):
    grid = lt.detect_grid(make_page(dotted, angle))
    assert len(grid.rows) == lt.ROWS + 1 and len(grid.columns) == len(lt.COLUMN_TEMPLATE)
    xc = (TRUE_COLS[3] + TRUE_COLS[4]) / 2
    for k, y in enumerate(TRUE_ROWS):
        ex, ey = expected(angle, xc, y)
        assert abs(grid.rows[k].at(ex) - ey) <= 3, (k, grid.rows[k].at(ex), ey)
    for k in (3, 4):
        ex, ey = expected(angle, TRUE_COLS[k], 800)
        assert abs(grid.columns[k].at(ey) - ex) <= 3


def test_cells_ink_struck_and_status():
    img = make_page()
    cells = lt.score_cells(img, lt.detect_grid(img), *lt.BIRTH_YEAR_COLUMN)
    assert [c.row for c in cells] == list(range(1, 28))
    assert all(c.geometric_status == "verified" for c in cells)
    for c in cells:
        assert (c.ink_fraction >= lp.EMPTY_INK) == (c.row in FILLED), (c.row, c.ink_fraction)
    assert [c.row for c in cells if c.struck_through] == [7]
    original, pre = lt.crop(img, cells[0])
    assert original.ndim == 3 and pre.ndim == 2 and pre.shape[0] > 50


def test_missing_rulings_are_interpolated_and_flagged():
    img = make_page(erase=range(10, 14))
    grid = lt.detect_grid(img)
    flagged = {f for f in grid.flags if f.endswith("_interpolated")}
    assert {f"row_boundary_{k}_interpolated" for k in range(10, 14)} <= flagged
    for k in range(10, 14):
        assert abs(grid.rows[k].at(800) - TRUE_ROWS[k]) <= 4  # placed by the spacing prior
    cells = lt.score_cells(img, grid, *lt.BIRTH_YEAR_COLUMN)
    assert {c.row for c in cells if c.geometric_status == "uncertain"} >= {10, 11, 12, 13, 14}


def test_extract_pages_returns_embedded_jpeg(tmp_path):
    pdf = tmp_path / "two.pdf"
    pages = [
        Image.new("RGB", (300, 200), (200, 170, 120)),
        Image.new("RGB", (310, 210), (190, 160, 110)),
    ]
    pages[0].save(pdf, save_all=True, append_images=pages[1:])
    jpegs = lt.extract_pages(pdf)
    assert [lt.decode(j).shape[:2] for j in jpegs] == [(200, 300), (210, 310)]


def _cell(page: int, row: int, status: str = "verified", flags: str = "") -> dict:
    return {
        "cell_id": f"x-f{page:03d}-r{row:02d}",
        "original_page_number": page,
        "printed_row_number": row,
        "geometric_status": status,
        "geometric_confidence": 1.0 if status == "verified" else 0.5,
        "quality_flags": flags,
    }


def _rec(rid: str, page: int, row: int, sub: int = 0, suffix: str = "0") -> dict:
    return {
        "ROTEMAN_ID": rid,
        "page": page,
        "row_no": row,
        "subrow": sub,
        "page_suffix": suffix,
        "BIRTH_YEAR": "1850",
        "BIRTH_DATE_TYPE": "Reported",
        "BIRTH_ESTIMATION": "Exact",
    }


def test_alignment_statuses_never_force_one_to_one():
    cells = [
        _cell(1, 1),
        _cell(1, 2),
        _cell(1, 3, flags="empty"),
        _cell(1, 4, "uncertain"),
        _cell(1, 5, "rejected"),
        _cell(1, 6),
    ]
    records = [
        _rec("A", 1, 1),
        _rec("B0", 1, 2, 0),
        _rec("B1", 1, 2, 1),
        _rec("C", 1, 3),
        _rec("D", 1, 4),
        _rec("E", 1, 5),
        _rec("F", 1, 7, suffix="A"),
        _rec("G", 1, 0),
        _rec("H", 9, 1),
    ]
    alignment, orphans = lp.align(cells, records, folios=2)
    status = {a["roteman_id"]: a["validation_status"] for a in alignment}
    assert status == {
        "A": "geometrically_verified",
        "B0": "ambiguous",
        "B1": "ambiguous",
        "C": "ambiguous",
        "D": "register_linked",
        "E": "rejected",
        "F": "unmatched",
        "G": "unmatched",
        "H": "unmatched",
    }
    assert all(a["transcription_status"] == "unverified" for a in alignment)
    assert [o["cell_id"] for o in orphans] == ["x-f001-r06"]


def test_evaluate_counts_row_indexing():
    rows = [[float(y), 0.0, 1] for y in TRUE_ROWS]
    cols = [[float(x), 0.0, 4, 0.0] for x in TRUE_COLS]
    page = {"folio": 2, "processed": True, "grid": {"rows": rows, "columns": cols}}
    centers = [y - 8 for y in TRUE_ROWS[1:]]
    centers[5] = TRUE_ROWS[6] + 10  # an annotation that falls in the next row
    ann = {
        "uncertainty_px": {"row_number_center_y": 5},
        "folios": {
            "2": {
                "row_number_center_y": centers,
                "birth_year_column_x": {
                    "top": {"y": 300, "left": TRUE_COLS[3] + 2, "right": TRUE_COLS[4]}
                },
            }
        },
    }
    result = lp.evaluate([page], ann)
    assert result["rows_correctly_indexed"] == 26 and result["rows_annotated"] == 27
    assert result["column_border_abs_error_px"]["max"] == 2.0
    json.dumps(result)


# --- Sprint 1.5: v3 rows, strike-throughs, content flags, resolution facts ----------------

STRIKE_ABOVE = np.random.default_rng(7).integers(5, 10, lt.ROWS)  # px above each ruling


def make_struck_page(number_offset: int = 4) -> np.ndarray:
    """Faint dotted rulings, printed row numbers left of the column-1 border, and a solid
    strike-through 5-9 px above the lower ruling of every row across columns 1-7, as on
    folio 10 (the known failure). Column 8 keeps only the ruling."""
    img = np.full((1500, 1200, 3), PAPER, np.uint8)
    ink, faint = (40, 40, 40), (95, 125, 150)
    for y in (90, 111):
        cv2.line(img, (20, y), (1150, y), ink, 2)
    cv2.line(img, (20, B0), (1150, B0), ink, 1)
    for k, y in enumerate(TRUE_ROWS[1:], 1):
        for x in range(20, 1150, 5):
            cv2.line(img, (x, y), (x + 1, y), faint, 1)
        cv2.putText(
            img, str(k), (TRUE_COLS[0] - 13, y - number_offset + 4),
            cv2.FONT_HERSHEY_PLAIN, 0.6, ink, 1,
        )  # fmt: skip
        yy = y - int(STRIKE_ABOVE[k - 1])
        cv2.line(img, (TRUE_COLS[0] + 30, yy), (TRUE_COLS[7] - 4, yy + 1), ink, 2)
    for x in TRUE_COLS:
        cv2.line(img, (x, 60), (x, 1490), ink, 2)
    return img


def test_v3_keeps_boundaries_on_rulings_under_strike_throughs():
    img = make_struck_page()
    grid, diag = lt.detect_grid_v3(img, seams=[])
    xc = (TRUE_COLS[3] + TRUE_COLS[4]) / 2
    errors = [abs(grid.rows[k].at(xc) - TRUE_ROWS[k]) for k in range(1, lt.ROWS + 1)]
    assert max(errors) <= 3, errors
    assert diag["number_to_boundary_offset"] is not None
    assert abs(diag["number_to_boundary_offset"] - 4) <= 3


def test_number_prior_keeps_the_dp_off_strike_throughs():
    """The Sprint 1.4 failure at profile level: strikes stronger than the faint rulings and
    roughly one pitch apart. Without the prior the DP follows the strikes; with the
    number-predicted positions it stays on the rulings."""
    pitch, b0 = 46.0, 200
    rulings = [b0 + 58 + (k - 1) * 46 for k in range(1, lt.ROWS + 1)]
    profile = np.zeros(1600)
    profile[b0] = 1.0
    for k, y in enumerate(rulings):
        profile[y] = 0.3
        profile[y - int(STRIKE_ABOVE[k])] = 0.9
    plain = lt.place_rows(profile, b0, pitch)[1:]
    assert sum(p != y for p, y in zip(plain, rulings, strict=True)) >= 20
    anchored = lt._chain(
        profile, {b0: 0.0}, [58.0] + [pitch] * (lt.ROWS - 1), 6, 0.02,
        [float(y) for y in rulings], lt.ANCHOR_WEIGHT,
    )[1:]  # fmt: skip
    assert anchored == rulings


def test_number_offset_prefers_the_regular_ruling_offset():
    numbers = np.arange(300.0, 300 + 27 * 46, 46)
    profile = np.zeros(1700)
    rng = np.random.default_rng(1)
    for n in numbers:
        profile[int(n + 4)] = 0.4  # printed ruling, always 4 px below the number
        profile[int(n - rng.integers(2, 9))] = 0.9  # strike-through, stronger, scattered
    assert lt.number_offset(profile, numbers) == 4.0


def test_truncation_and_second_entry_flags():
    img = np.full((300, 300), 0, np.uint8)
    rulings = np.zeros_like(img)
    cv2.line(img, (100, 140), (100, 200), 255, 2)  # stroke crossing the bottom edge
    assert lt.truncation(img, rulings, (50, 50, 250, 170)) == ["truncated_bottom"]
    assert lt.truncation(img, rulings, (50, 50, 250, 250)) == []

    page = make_page()
    grid = lt.detect_grid(page)
    binary = lt.binarize(cv2.cvtColor(page, cv2.COLOR_BGR2GRAY))
    ink = cv2.bitwise_and(binary, cv2.bitwise_not(lt.grid_mask(binary.shape, grid)))
    assert lt.second_entry_coverage(ink, grid, 20) < lt.SECOND_ENTRY_COVERAGE
    y = TRUE_ROWS[20] + 11
    cv2.putText(
        page, "1879 Dec 31", (TRUE_COLS[3] + 2, y), cv2.FONT_HERSHEY_PLAIN, 0.8, (30, 30, 60), 1
    )
    binary = lt.binarize(cv2.cvtColor(page, cv2.COLOR_BGR2GRAY))
    ink = cv2.bitwise_and(binary, cv2.bitwise_not(lt.grid_mask(binary.shape, grid)))
    assert lt.second_entry_coverage(ink, grid, 20) >= lt.SECOND_ENTRY_COVERAGE


def test_v3_cells_keep_geometry_and_content_flags_apart():
    img = make_page()
    grid, _ = lt.detect_grid_v3(img, seams=[])
    scored = lt.score_cells_v3(img, grid, *lt.BIRTH_YEAR_COLUMN)
    assert [c.row for c, _, _ in scored] == list(range(1, 28))
    assert all(c.geometric_status == "verified" for c, _, _ in scored)
    assert all(not any(f.startswith("truncated") for f in c.flags) for c, _, _ in scored)


def test_jpeg_facts_reads_quality_and_subsampling(tmp_path):
    import io

    from swedish_htr import ledger_study

    buf = io.BytesIO()
    Image.new("RGB", (64, 48), (200, 170, 120)).save(buf, "JPEG", quality=75, subsampling=2)
    facts = ledger_study.jpeg_facts(buf.getvalue())
    assert (facts["width"], facts["height"], facts["chroma_subsampling"]) == (64, 48, "4:2:0")
    assert abs(facts["ijg_equivalent_quality"] - 75) <= 2
