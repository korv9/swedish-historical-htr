"""Classical-CV table extraction for Rotemansarkivet ward ledgers (Sprint 1.4 pilot).

Pipeline per register spread (left page, first scan strip, which holds columns 1-8):

1. Extract the embedded page JPEG from the PDF unchanged (originals are never modified).
2. Grayscale, adaptive threshold, and morphological opening with long horizontal and
   vertical kernels: masks of the printed rulings.
3. Columns: match a template of column-boundary offsets to the vertical-ruling profile,
   per horizontal band, and fit each boundary as x = c + d*y.
4. Rows: find ruling peaks in two narrow, mostly handwriting-free bands (column 2 and
   columns 5-7), then track the 28 boundaries B0..B27 sequentially from the header
   rule with a local spacing model. Missing rulings are interpolated and flagged; the
   expected 27 rows are a validation constraint, never forced.
5. Cells: intersect the fitted lines, score the geometry, crop original and
   preprocessed images, and measure ink, red overlay and strike-through.

Coordinates are pixels of the embedded JPEG, origin top-left.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
import pypdf

# Column-boundary offsets (px) relative to the column 1|2 rule, measured on development
# folios. Index: 0 = left border of column 1, 1 = 1|2, 2 = 2|3, 3 = 3|4, 4 = 4|5,
# 5 = 5|6, 6 = 6|7, 7 = 7|8. Column 4 (birth year) lies between boundaries 3 and 4.
COLUMN_TEMPLATE = (-618, 0, 93, 125, 173, 220, 246, 273)
BIRTH_YEAR_COLUMN = (3, 4)
ROWS = 27
# Clerks write on the lower ruling of a row: descenders reach ~12 px below it, and the
# previous row's descenders fill the top ~8 px. Crop band relative to the printed cell:
# (horizontal margin, top margin, bottom margin); a negative margin trims.
WRITING_BAND = (8, -8, 14)


class LedgerTableError(Exception):
    """Raised when a page cannot be processed."""


@dataclass
class Line:
    """A fitted ruling: pos = a + b * t (t is y for vertical, x for horizontal lines)."""

    a: float
    b: float
    measured: int  # number of bands in which the ruling was found
    residual: float = 0.0

    def at(self, t: float) -> float:
        return self.a + self.b * t


@dataclass
class Grid:
    columns: list[Line]
    rows: list[Line]  # B0..B27
    flags: list[str] = field(default_factory=list)
    row_spacing: float = 0.0


def extract_pages(pdf: Path) -> list[bytes]:
    """Return the single embedded image of every PDF page, byte for byte."""
    pages = []
    for number, page in enumerate(pypdf.PdfReader(pdf).pages, 1):
        images = list(page.images)
        if len(images) != 1:
            raise LedgerTableError(f"{pdf} page {number}: expected 1 image, found {len(images)}")
        pages.append(images[0].data)
    return pages


def decode(jpeg: bytes) -> np.ndarray:
    image = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise LedgerTableError("image could not be decoded")
    return image


def binarize(gray: np.ndarray, block: int = 31, c: int = 10) -> np.ndarray:
    """Ink and rulings as 255 on 0 (adaptive Gaussian threshold, inverted)."""
    return cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, block, c
    )


def line_masks(
    binary: np.ndarray, length: int = 40, bridge: bool = True
) -> tuple[np.ndarray, np.ndarray]:
    """Horizontal and vertical ruling masks by morphological opening.

    `bridge` closes 9 px horizontal gaps first, so the dotted row rulings of later folios
    survive the opening. It also merges some handwriting, so use it for line detection
    only, not for removing rulings from cell images."""
    bridged = binary
    if bridge:
        bridged = cv2.morphologyEx(
            binary, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (9, 1))
        )
    h = cv2.morphologyEx(
        bridged, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (length, 1))
    )
    v = cv2.morphologyEx(
        binary, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, length))
    )
    return h, v


def normalize(gray: np.ndarray) -> np.ndarray:
    """Flatten the paper background (divide by a large closing) keeping stroke grey levels."""
    background = cv2.morphologyEx(
        gray, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (25, 25))
    )
    return cv2.divide(gray, background, scale=255)


def peaks(profile: np.ndarray, height: float, distance: int) -> list[int]:
    """Local maxima >= height, strongest first, at least `distance` apart; sorted."""
    p = profile
    candidates = [
        i for i in range(1, len(p) - 1) if p[i] >= height and p[i] >= p[i - 1] and p[i] >= p[i + 1]
    ]
    candidates.sort(key=lambda i: -p[i])
    keep: list[int] = []
    for i in candidates:
        if all(abs(i - j) >= distance for j in keep):
            keep.append(i)
    return sorted(keep)


def _refine(profile: np.ndarray, guess: float, window: int, height: float) -> int | None:
    lo, hi = max(0, int(guess) - window), min(len(profile), int(guess) + window + 1)
    if lo >= hi:
        return None
    i = lo + int(np.argmax(profile[lo:hi]))
    return i if profile[i] >= height else None


def _fit(ts: list[float], ps: list[float], slope: float) -> Line:
    if len(ts) >= 2:
        b, a = np.polyfit(ts, ps, 1)
        res = float(np.max(np.abs(np.polyval([b, a], ts) - ps)))
        return Line(float(a), float(b), len(ts), res)
    if len(ts) == 1:
        return Line(ps[0] - slope * ts[0], slope, 1)
    raise LedgerTableError("cannot fit a line without points")


def detect_columns(v: np.ndarray, y0: int, y1: int, bands: int = 4) -> tuple[list[Line], list[str]]:
    """Fit the template column boundaries in the left strip."""
    flags: list[str] = []
    width = min(v.shape[1], 1100)
    edges = np.linspace(y0, y1, bands + 1).astype(int)
    points: list[list[tuple[float, float]]] = [[] for _ in COLUMN_TEMPLATE]
    for top, bottom in itertools.pairwise(edges):
        profile = v[top:bottom, :width].sum(0) / 255 / (bottom - top)
        smooth = np.convolve(profile, np.ones(5), "same")
        best, best_score = None, -1.0
        for shift in range(-COLUMN_TEMPLATE[0] + 5, width - COLUMN_TEMPLATE[-1] - 5):
            score = sum(smooth[shift + o] for o in COLUMN_TEMPLATE)
            if score > best_score:
                best, best_score = shift, score
        if best is None:
            continue
        for k, offset in enumerate(COLUMN_TEMPLATE):
            x = _refine(smooth, best + offset, 6, 0.6)
            if x is not None:
                points[k].append(((top + bottom) / 2, float(x)))
    slopes = [np.polyfit(*zip(*p, strict=True), 1)[0] for p in points if len(p) >= 2]
    slope = float(np.median(slopes)) if slopes else 0.0
    lines = []
    for k, p in enumerate(points):
        if not p:
            raise LedgerTableError(f"column boundary {k} not found")
        if len(p) < bands:
            flags.append(f"column_{k}_found_in_{len(p)}_of_{bands}_bands")
        lines.append(_fit([t for t, _ in p], [x for _, x in p], slope))
    return lines, flags


def _row_profile(
    h: np.ndarray, columns: list[Line], left: int, right: int, ys: slice
) -> tuple[np.ndarray, float]:
    """Mean horizontal-ruling density between two column boundaries; returns profile, x centre."""
    ymid = (ys.start + ys.stop) / 2
    x0 = int(columns[left].at(ymid)) + 4
    x1 = int(columns[right].at(ymid)) - 4
    return h[:, x0:x1].sum(1) / 255 / max(1, x1 - x0), (x0 + x1) / 2


def _spacing(profile: np.ndarray, lo: int, hi: int) -> float:
    """Dominant row pitch of the table body from the profile's autocorrelation."""
    body = profile[lo:hi] - profile[lo:hi].mean()
    lags = range(40, 52)
    return float(max(lags, key=lambda lag: float(np.dot(body[:-lag], body[lag:]))))


def _chain(
    profile: np.ndarray,
    starts: dict[int, float],
    nominals: list[float],
    window: int,
    weight: float,
    prior: list[float | None] | None = None,
    prior_weight: float = 0.0,
    prior_cap: float = 100.0,
) -> list[int]:
    """Dynamic programming over a chain of positions: maximise profile evidence minus a
    quadratic penalty on step deviations from `nominals` and, optionally, a capped quadratic
    penalty on the distance of position k+1 to `prior[k]`. Returns start plus one per step."""
    n = len(profile)
    score = dict(starts)
    back: list[dict[int, int]] = []
    for k, nominal in enumerate(nominals):
        target = prior[k] if prior is not None else None
        nxt: dict[int, float] = {}
        arg: dict[int, int] = {}
        for y, s in score.items():
            for d in range(int(nominal) - window, int(nominal) + window + 1):
                t = y + d
                evidence = float(profile[t]) if t < n else 0.0
                v = s + evidence - weight * (d - nominal) ** 2
                if target is not None:
                    v -= prior_weight * min((t - target) ** 2, prior_cap)
                if v > nxt.get(t, -1e9):
                    nxt[t], arg[t] = v, y
        score = nxt
        back.append(arg)
    y = max(score, key=score.get)
    path = [y]
    for arg in reversed(back):
        y = arg[y]
        path.append(y)
    return path[::-1]


def place_rows(
    profile: np.ndarray, b0: int, pitch: float, first: float = 58.0, weight: float = 0.02
) -> list[int]:
    """Globally place B1..B27 below B0 by dynamic programming: maximise ruling evidence
    minus a quadratic penalty on deviations from the expected row height."""
    return _chain(profile, {b0: 0.0}, [first] + [pitch] * (ROWS - 1), 6, weight)


def detect_rows(h: np.ndarray, columns: list[Line]) -> tuple[list[Line], list[str], float]:
    """Place B0..B27: header rule as anchor, dynamic programming over the ruling profile,
    then per-band refinement. Boundaries without nearby ruling evidence are flagged."""
    flags: list[str] = []
    height = h.shape[0]
    bands = [
        _row_profile(h, columns, 1, 2, slice(0, height)),
        _row_profile(h, columns, 4, 7, slice(0, height)),
    ]
    combined = np.clip((bands[0][0] + bands[1][0]) / 2, 0, 1)
    b0, pitch = _header(combined, height)
    path = place_rows(combined, b0, pitch)
    xs = [bands[0][1], bands[1][1]]
    per_band = [
        [_refine(b[0], y, 3, 0.25) if y < height - 2 else None for y in path] for b in bands
    ]
    slopes = [
        (b - a) / (xs[1] - xs[0])
        for a, b in zip(*per_band, strict=True)
        if a is not None and b is not None
    ]
    slope = float(np.median(slopes)) if slopes else 0.0
    rows = []
    for k, y in enumerate(path):
        ts = [xs[i] for i in range(2) if per_band[i][k] is not None]
        ps = [float(per_band[i][k]) for i in range(2) if per_band[i][k] is not None]
        if ts:
            rows.append(_fit(ts, ps, slope))
        else:
            rows.append(Line(y - slope * (xs[0] + xs[1]) / 2, slope, 0))
            flags.append(f"row_boundary_{k}_interpolated")
        if y >= height - 2:
            flags.append(f"row_boundary_{k}_outside_image")
    return rows, flags, pitch


def _header(combined: np.ndarray, height: int) -> tuple[int, float]:
    """B0 (header bottom rule) and the row pitch from the combined ruling profile."""
    found = peaks(combined, 0.3, 12)
    # Header: the strongest pair of rules 15-25 px apart in the top 400 px is the top
    # double rule; the header bottom (B0) is the strongest rule 100-130 px below it.
    # v2 (post-evaluation): v1 took the first pair 18-24 px apart anywhere on the page and
    # failed on a reserved folio whose double rule is 17 px apart.
    pairs = [
        (combined[p] + combined[q], p)
        for p in found
        for q in found
        if p < 400 and 15 <= q - p <= 25
    ]
    top = max(pairs)[1] if pairs else None
    if top is None:
        raise LedgerTableError("header double rule not found")
    window = combined[top + 100 : top + 131]
    if window.size == 0:
        raise LedgerTableError(
            f"header bottom rule search window outside the image (double rule at y={top})"
        )
    b0 = top + 100 + int(np.argmax(window))
    return b0, _spacing(combined, b0 + 60, min(height, b0 + 60 + 20 * 46))


def detect_grid(image: np.ndarray) -> Grid:
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    h, v = line_masks(binarize(gray))
    columns, cflags = detect_columns(v, 300, min(gray.shape[0] - 20, 1350))
    rows, rflags, spacing = detect_rows(h, columns)
    return Grid(columns, rows, cflags + rflags, spacing)


# --- v3 (Sprint 1.5): row-number anchors, a third ruling band, strike-through flags ---------

# Thresholds of v3, chosen on folios already inspected in Sprint 1.4 (development values).
NUMBER_CLIP, NUMBER_WEIGHT = 4.0, 0.05  # row-number DP: profile cap and step penalty
NUMBER_MIN_STRENGTH = 1.0  # mean ink pixels per scan line at a number centre
ANCHOR_WEIGHT = 0.05  # prior pull of the number-predicted boundary in the row DP
BAND_DISAGREEMENT_PX = 4.0
ANCHOR_DISAGREEMENT_PX = 6.0
NUMBER_OFFSET_RANGE_PX = 15.0  # search range of boundary minus number centre
NUMBER_OFFSET_MIN_SUPPORT = 8.0  # kernel-density height: about 8 rows must agree


def row_number_centres(
    binary: np.ndarray, col0: Line, b0: float, pitch: float
) -> tuple[np.ndarray, np.ndarray]:
    """Centres (y) of the 27 printed row numbers left of the column-1 border, and the ink
    strength at each centre. The numbers are printed, so they are an anchor independent of
    the rulings and of the handwriting."""
    height = binary.shape[0]
    xs = np.round([col0.at(y) for y in range(height)]).astype(int)
    profile = np.array(
        [binary[y, max(0, x - 13) : max(0, x - 3)].sum() / 255 for y, x in enumerate(xs)]
    )
    profile = np.minimum(np.convolve(profile, np.ones(5) / 5, "same"), NUMBER_CLIP)
    # Row 1 is 58 px tall and its number sits a few px above its lower ruling.
    starts = {y: float(profile[y]) for y in range(int(b0) + 35, min(height, int(b0) + 76))}
    path = _chain(profile, starts, [pitch] * (ROWS - 1), 8, NUMBER_WEIGHT)
    centres, strength = [], []
    for y in path:
        lo, hi = max(0, y - 5), min(height, y + 6)
        w = profile[lo:hi]
        c = float((np.arange(lo, hi) * w).sum() / w.sum()) if w.sum() > 0 else float(y)
        centres.append(c)
        strength.append(float(profile[min(height - 1, round(c))]))
    return np.array(centres), np.array(strength)


def number_offset(combined: np.ndarray, numbers: np.ndarray) -> float | None:
    """Page offset from printed row-number centres to their lower ruling.

    Printed numbers and printed rulings keep one offset per page, while strike-throughs sit
    at a different height on every row. The offset is therefore the mode (Gaussian kernel,
    sigma 1 px) of ruling-peak minus number-centre differences, not their median.
    (Sprint 1.5 development: the median of a first DP pass inherited the strike-through
    bias on folio 13, and the most total evidence chose regular strikes on folio 10.)"""
    peak_ys = np.array(peaks(combined, 0.25, 3), float)
    diffs = (peak_ys[None, :] - numbers[:, None]).ravel()
    diffs = diffs[np.abs(diffs) <= NUMBER_OFFSET_RANGE_PX]
    if diffs.size == 0:
        return None
    grid = np.arange(-NUMBER_OFFSET_RANGE_PX, NUMBER_OFFSET_RANGE_PX + 0.01, 0.5)
    density = np.exp(-0.5 * (diffs[None, :] - grid[:, None]) ** 2).sum(1)
    best = int(np.argmax(density))
    return float(grid[best]) if density[best] >= NUMBER_OFFSET_MIN_SUPPORT else None


def _band_c(
    h: np.ndarray, columns: list[Line], seams: list[int]
) -> tuple[np.ndarray, float] | None:
    """Ruling profile of column 8, right of the date columns, where strike-throughs of the
    entries usually end. It stops before the first scan seam: rows shift across a seam."""
    ymid = h.shape[0] / 2
    x0 = int(columns[7].at(ymid)) + 6
    x1 = min([x0 + 200, h.shape[1]] + [s - 4 for s in seams if s > x0])
    if x1 - x0 < 60:
        return None
    return h[:, x0:x1].sum(1) / 255 / (x1 - x0), (x0 + x1) / 2


def detect_rows_v3(
    h: np.ndarray, binary: np.ndarray, columns: list[Line], seams: list[int]
) -> tuple[list[Line], list[str], float, dict]:
    """v3 rows: v2 header and pitch; DP over three ruling bands with a soft prior from the
    printed row numbers; each boundary fitted with the page slope; disagreements flagged."""
    flags: list[str] = []
    height = h.shape[0]
    bands = [
        _row_profile(h, columns, 1, 2, slice(0, height)),
        _row_profile(h, columns, 4, 7, slice(0, height)),
    ]
    b0, pitch = _header(np.clip((bands[0][0] + bands[1][0]) / 2, 0, 1), height)
    c = _band_c(h, columns, seams)
    if c is not None:
        bands.append(c)
    combined = np.clip(np.mean([b[0] for b in bands], axis=0), 0, 1)
    numbers, strength = row_number_centres(binary, columns[0], b0, pitch)
    usable = (strength >= NUMBER_MIN_STRENGTH) & (numbers < height - 2)
    delta = number_offset(combined, numbers[usable]) if usable.sum() >= 10 else None
    if delta is None:
        flags.append("row_numbers_unusable")
    prior: list[float | None] = [
        float(n + delta) if delta is not None and u else None
        for n, u in zip(numbers, usable, strict=True)
    ]
    path = _chain(combined, {b0: 0.0}, [58.0] + [pitch] * (ROWS - 1), 6, 0.02, prior, ANCHOR_WEIGHT)
    xs = [b[1] for b in bands]
    per_band = [
        [_refine(b[0], y, 3, 0.25) if y < height - 2 else None for y in path] for b in bands
    ]
    slopes = []
    for k in range(len(path)):
        pts = [(xs[i], per_band[i][k]) for i in range(len(bands)) if per_band[i][k] is not None]
        if len(pts) >= 2 and pts[-1][0] - pts[0][0] > 150:
            slopes.append(np.polyfit(*zip(*pts, strict=True), 1)[0])
    slope = float(np.median(slopes)) if slopes else 0.0
    x_mid = float(np.mean(xs))
    rows = []
    for k, y in enumerate(path):
        pts = [
            (xs[i], float(per_band[i][k])) for i in range(len(bands)) if per_band[i][k] is not None
        ]
        if pts:
            a = float(np.median([py - slope * px for px, py in pts]))
            spread = max(abs(py - (a + slope * px)) for px, py in pts)
            rows.append(Line(a, slope, len(pts), round(spread, 1)))
            if spread > BAND_DISAGREEMENT_PX:
                flags.append(f"row_boundary_{k}_band_disagreement")
            if [i for i in range(len(bands)) if per_band[i][k] is not None] == [1]:
                flags.append(f"row_boundary_{k}_date_band_only")
        else:
            rows.append(Line(y - slope * x_mid, slope, 0))
            flags.append(f"row_boundary_{k}_interpolated")
        if (
            k >= 1
            and prior[k - 1] is not None
            and abs(rows[k].at(x_mid) - prior[k - 1]) > ANCHOR_DISAGREEMENT_PX
        ):
            flags.append(f"row_boundary_{k}_anchor_disagreement")
        if y >= height - 2:
            flags.append(f"row_boundary_{k}_outside_image")
    diagnostics = {
        "row_number_centres": [round(float(n), 1) for n in numbers],
        "row_number_strength": [round(float(s), 2) for s in strength],
        "number_to_boundary_offset": None if delta is None else round(delta, 1),
        "row_slope": round(slope, 5),
        "bands": len(bands),
    }
    return rows, flags, pitch, diagnostics


def detect_grid_v3(image: np.ndarray, seams: list[int]) -> tuple[Grid, dict]:
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    binary = binarize(gray)
    h, v = line_masks(binary)
    columns, cflags = detect_columns(v, 300, min(gray.shape[0] - 20, 1350))
    rows, rflags, spacing, diagnostics = detect_rows_v3(h, binary, columns, seams)
    return Grid(columns, rows, cflags + rflags, spacing), diagnostics


def _intersect(row: Line, col: Line) -> tuple[float, float]:
    # y = row.a + row.b x ; x = col.a + col.b y  -> solve
    y = (row.a + row.b * col.a) / (1 - row.b * col.b)
    return col.at(y), y


def cell_quad(grid: Grid, row: int, left: int, right: int) -> np.ndarray:
    """Corners (tl, tr, br, bl) of printed row `row` (1..27) between two column boundaries."""
    top, bottom = grid.rows[row - 1], grid.rows[row]
    cl, cr = grid.columns[left], grid.columns[right]
    return np.array(
        [_intersect(top, cl), _intersect(top, cr), _intersect(bottom, cr), _intersect(bottom, cl)],
        np.float32,
    )


@dataclass
class Cell:
    row: int
    quad: np.ndarray
    bbox: tuple[int, int, int, int]
    confidence: float
    geometric_status: str
    flags: list[str]
    ink_fraction: float
    red_fraction: float
    struck_through: bool


def writing_band(quad: np.ndarray) -> np.ndarray:
    """The cell quad shifted to where the row's handwriting sits (no horizontal margin)."""
    q = quad.copy()
    q[[0, 1], 1] -= WRITING_BAND[1]
    q[[2, 3], 1] += WRITING_BAND[2]
    return q


def grid_mask(shape: tuple[int, ...], grid: Grid, thickness: int = 7) -> np.ndarray:
    """A strip along every fitted ruling (solid or dotted), to exclude from ink measures."""
    mask = np.zeros(shape[:2], np.uint8)
    hgt, wid = shape[:2]
    for c in grid.columns:
        cv2.line(mask, (round(c.at(0)), 0), (round(c.at(hgt)), hgt), 255, thickness)
    for r in grid.rows:
        cv2.line(mask, (0, round(r.at(0))), (wid, round(r.at(wid))), 255, thickness)
    return mask


def _ink(binary: np.ndarray, rulings: np.ndarray, quad: np.ndarray) -> float:
    """Share of handwriting pixels in the writing band, rulings excluded."""
    mask = np.zeros(binary.shape, np.uint8)
    cv2.fillConvexPoly(mask, writing_band(quad).astype(np.int32), 255)
    mask = cv2.bitwise_and(mask, cv2.bitwise_not(rulings))
    area = int(mask.sum() / 255)
    if area == 0:
        return 0.0
    return float(cv2.bitwise_and(binary, mask).sum() / 255 / area)


def _red(hsv: np.ndarray, quad: np.ndarray) -> float:
    quad = writing_band(quad)
    mask = np.zeros(hsv.shape[:2], np.uint8)
    cv2.fillConvexPoly(mask, quad.astype(np.int32), 255)
    hue, sat, val = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    red = ((hue <= 8) | (hue >= 170)) & (sat >= 90) & (val >= 80) & (mask > 0)
    return float(red.sum() / max(1, (mask > 0).sum()))


def _struck(binary: np.ndarray, grid: Grid, row: int) -> bool:
    """A long horizontal stroke inside the row interior of column 1 (not on a ruling)."""
    quad = cell_quad(grid, row, 0, 1)
    x0, x1 = int(quad[:, 0].min()) + 10, int(quad[:, 0].max()) - 10
    y0, y1 = int(quad[:, 1].min()) + 7, int(quad[:, 1].max()) - 7
    if x1 - x0 < 150 or y1 <= y0:
        return False
    region = binary[y0:y1, x0:x1]
    long = cv2.morphologyEx(
        region, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (150, 1))
    )
    return bool(long.any())


def score_cells(image: np.ndarray, grid: Grid, left: int, right: int) -> list[Cell]:
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    binary = binarize(gray)
    rulings = grid_mask(binary.shape, grid)
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    height, width = gray.shape
    cells = []
    for row in range(1, ROWS + 1):
        quad = cell_quad(grid, row, left, right)
        flags = []
        confidence = 1.0
        for k in (row - 1, row):
            if grid.rows[k].measured == 0:
                flags.append(f"boundary_{k}_interpolated")
                confidence -= 0.3
            elif grid.rows[k].measured == 1:
                confidence -= 0.1
        for k in (left, right):
            if grid.columns[k].residual > 3:
                flags.append(f"column_{k}_residual_{grid.columns[k].residual:.1f}px")
                confidence -= 0.2
        cell_height = float(np.mean([quad[3, 1] - quad[0, 1], quad[2, 1] - quad[1, 1]]))
        nominal = 58.0 if row == 1 else grid.row_spacing
        if abs(cell_height - nominal) > 6:
            flags.append(f"row_height_{cell_height:.0f}px")
            confidence -= 0.3
        x0, y0 = np.floor(quad.min(0)).astype(int)
        x1, y1 = np.ceil(quad.max(0)).astype(int)
        if y1 > height - 1 or y0 < 0 or x0 < 0 or x1 > width - 1:
            flags.append("outside_image")
            status = "rejected"
            confidence = 0.0
        else:
            status = "verified" if confidence >= 0.8 else "uncertain"
        confidence = max(0.0, round(confidence, 2))
        ink = _ink(binary, rulings, quad) if status != "rejected" else 0.0
        red = _red(hsv, quad) if status != "rejected" else 0.0
        struck = _struck(binary, grid, row) if status != "rejected" else False
        cells.append(
            Cell(
                row,
                quad,
                (int(x0), int(y0), int(x1), int(y1)),
                confidence,
                status,
                flags,
                ink,
                red,
                struck,
            )
        )
    return cells


GEOMETRY_PENALTIES = {  # v3: boundary flag -> confidence penalty (development values)
    "interpolated": 0.3,
    "band_disagreement": 0.3,
    "anchor_disagreement": 0.4,
    "date_band_only": 0.1,
}
SECOND_ENTRY_ZONE = (3, 16)  # px below the lower ruling: a second person is written here
SECOND_ENTRY_COVERAGE = 0.3  # share of date-column x positions with ink in that zone


def crop_box(image_shape: tuple[int, ...], cell: Cell) -> tuple[int, int, int, int]:
    """The axis-aligned box `crop` cuts (bbox plus WRITING_BAND margins, clipped)."""
    mx, top, bottom = WRITING_BAND
    x0, y0, x1, y1 = cell.bbox
    hgt, wid = image_shape[:2]
    return max(0, x0 - mx), max(0, y0 - top), min(wid, x1 + mx), min(hgt, y1 + bottom)


def truncation(
    binary: np.ndarray, rulings: np.ndarray, box: tuple[int, int, int, int]
) -> list[str]:
    """Edges of the crop that cut through handwriting: a stroke component that lies mostly
    inside the crop (40-95 % of its pixels) but crosses that edge."""
    x0, y0, x1, y1 = box
    pad = 15
    hgt, wid = binary.shape
    ox, oy = max(0, x0 - pad), max(0, y0 - pad)
    ink = cv2.bitwise_and(binary, cv2.bitwise_not(rulings))[
        oy : min(hgt, y1 + pad), ox : min(wid, x1 + pad)
    ]
    n, labels, stats, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    inside = np.zeros_like(labels, bool)
    inside[y0 - oy : y1 - oy, x0 - ox : x1 - ox] = True
    flags = set()
    for i in range(1, n):
        if stats[i, cv2.CC_STAT_AREA] < 15:
            continue
        comp = labels == i
        share = (comp & inside).sum() / stats[i, cv2.CC_STAT_AREA]
        if not 0.4 <= share < 0.95:
            continue
        cx, cy, cw, ch = (stats[i, k] for k in range(4))
        cx, cy = cx + ox, cy + oy
        if cy < y0:
            flags.add("truncated_top")
        if cy + ch > y1:
            flags.add("truncated_bottom")
        if cx < x0 or cx + cw > x1:
            flags.add("truncated_side")
    return sorted(flags)


def second_entry_coverage(ink: np.ndarray, grid: Grid, row: int) -> float:
    """Share of x positions in the date columns (4-6) with handwriting just below row `row`'s
    lower ruling. Clerks wrote a second person of the same printed row there, in a smaller
    hand; otherwise the zone holds only thin descenders and ascenders. `ink` is the binary
    image without the fitted rulings. Strike-through strokes count as ink, which lowers the
    precision; removing them also removed struck second entries (Sprint 1.5 comparison
    against the local register sub-row counts), so the flag only marks rows for review."""
    if row >= ROWS:
        return 0.0
    lower = grid.rows[row]
    x0 = int(grid.columns[3].at(lower.a)) + 3
    x1 = int(grid.columns[6].at(lower.a)) - 3
    hits = 0
    for x in range(x0, x1):
        y = lower.at(x)
        a, b = int(y + SECOND_ENTRY_ZONE[0]), int(y + SECOND_ENTRY_ZONE[1])
        if 0 <= a < b <= ink.shape[0] and ink[a:b, x].any():
            hits += 1
    return hits / max(1, x1 - x0)


def score_cells_v3(
    image: np.ndarray, grid: Grid, left: int, right: int
) -> list[tuple[Cell, list[str], float]]:
    """v2 cell scoring plus v3 boundary flags in the geometric confidence, and separate
    content flags (truncation, possible second entry) that do not change the geometry status.
    Returns (cell, content_flags, second_entry_coverage)."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    binary = binarize(gray)
    rulings = grid_mask(binary.shape, grid)
    ink = cv2.bitwise_and(binary, cv2.bitwise_not(rulings))
    out = []
    for cell in score_cells(image, grid, left, right):
        confidence = cell.confidence
        for k in (cell.row - 1, cell.row):
            for kind, penalty in GEOMETRY_PENALTIES.items():
                if kind == "interpolated":
                    continue  # already in the v2 confidence
                if f"row_boundary_{k}_{kind}" in grid.flags:
                    cell.flags.append(f"boundary_{k}_{kind}")
                    confidence -= penalty
        if cell.geometric_status != "rejected":
            cell.confidence = max(0.0, round(confidence, 2))
            cell.geometric_status = "verified" if cell.confidence >= 0.8 else "uncertain"
        content: list[str] = []
        coverage = 0.0
        if cell.geometric_status != "rejected":
            content += truncation(binary, rulings, crop_box(image.shape, cell))
            coverage = second_entry_coverage(ink, grid, cell.row)
            if coverage >= SECOND_ENTRY_COVERAGE:
                content.append("possible_second_entry")
        out.append((cell, content, round(coverage, 3)))
    return out


def crop(
    image: np.ndarray, cell: Cell, margin: tuple[int, int, int] = WRITING_BAND
) -> tuple[np.ndarray, np.ndarray]:
    """Original crop (axis-aligned bbox plus margin, untouched pixels) and a preprocessed crop
    (quad rectified, grayscale, background flattened).

    Margins are (horizontal, top, bottom); see WRITING_BAND."""
    mx, top, bottom = margin
    x0, y0, x1, y1 = cell.bbox
    hgt, wid = image.shape[:2]
    original = image[
        max(0, y0 - top) : min(hgt, y1 + bottom), max(0, x0 - mx) : min(wid, x1 + mx)
    ].copy()
    q = cell.quad.copy()
    q[[0, 3], 0] -= mx
    q[[1, 2], 0] += mx
    q[[0, 1], 1] -= top
    q[[2, 3], 1] += bottom
    w = round(math.dist(q[0], q[1]))
    ht = round(math.dist(q[0], q[3]))
    target = np.array([[0, 0], [w, 0], [w, ht], [0, ht]], np.float32)
    rectified = cv2.warpPerspective(
        image,
        cv2.getPerspectiveTransform(q, target),
        (w, ht),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_REPLICATE,
    )
    return original, normalize(cv2.cvtColor(rectified, cv2.COLOR_BGR2GRAY))


def seam_offsets(
    image: np.ndarray, step: int = 40, y0: int = 250, y1: int = 1350
) -> list[tuple[int, int, float]]:
    """Candidate scan seams: x positions where the horizontal-ruling profile of adjacent
    strips is vertically shifted (|shift| >= 3 px). Returns (x, shift, correlation)."""
    dark = 255 - cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float32)
    y1 = min(y1, dark.shape[0] - 1)
    profiles = []
    for x in range(0, dark.shape[1] - step, step):
        p = np.median(dark[y0:y1, x : x + step], axis=1)
        profiles.append(np.clip(p - cv2.blur(p.reshape(-1, 1), (1, 15)).ravel(), 0, None))
    out = []
    for i in range(len(profiles) - 1):
        a, b = profiles[i], profiles[i + 1]
        norm = float(np.linalg.norm(a) * np.linalg.norm(b)) or 1.0
        shift = max(range(-10, 11), key=lambda s: float(np.dot(a[10:-10], np.roll(b, s)[10:-10])))
        corr = float(np.dot(a[10:-10], np.roll(b, shift)[10:-10]) / norm)
        if abs(shift) >= 3 and corr >= 0.25:
            out.append(((i + 1) * step, shift, round(corr, 2)))
    return out
