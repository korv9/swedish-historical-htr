"""Exploratory analysis of the ARDIS date-string manifest built by swedish_htr.ardis.

Usage:
    uv run python -m swedish_htr.ardis_explore --root data/ardis --out data/ardis/report

Writes report.md, stats.json (aggregates), near_duplicate_conflicts.json (image ids) and
plots/*.png to --out, and image sample grids to
--out/samples/. Sample grids contain dataset images: the ARDIS licence forbids
redistribution, so keep them private (docs/datasets/ardis.md).
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image

# Readme.pdf (2019-03-29) per-part year statistics [min, max, mean, mode, std].
# Computed on the 2019 archives; the pinned 2020 Part I corrects one label (1934 -> 1902).
OFFICIAL_STATS = {
    "I": (1895, 1964, 1908.784, 1903, 11.157),
    "II": (1891, 1919, 1906.2496, 1901, 7.1322),
    "III": (1895, 1978, 1908.0316, 1902, 11.4192),
}
NEAR_DUPLICATE_BITS = 4  # dHash Hamming distance (of 64) treated as a near duplicate


def load_manifest(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def dhash(path: Path, size: int = 8) -> int:
    """64-bit difference hash of the grayscale image."""
    with Image.open(path) as im:
        a = np.asarray(im.convert("L").resize((size + 1, size), Image.Resampling.LANCZOS), np.int16)
    bits = (a[:, 1:] > a[:, :-1]).flatten()
    return int("".join("1" if b else "0" for b in bits), 2)


def near_duplicate_pairs(hashes: list[int], max_bits: int) -> list[tuple[int, int, int]]:
    """All index pairs (i < j) whose hashes differ in at most max_bits bits."""
    h = np.array(hashes, dtype=np.uint64)
    pairs = []
    for start in range(0, len(h), 512):
        block = h[start : start + 512]
        dist = np.bitwise_count(block[:, None] ^ h[None, :])
        for i, j in zip(*np.nonzero(dist <= max_bits), strict=True):
            gi = start + int(i)
            if gi < j:
                pairs.append((gi, int(j), int(dist[i, j])))
    return pairs


def _summary(values: list[float]) -> dict[str, float]:
    q = np.percentile(values, [1, 5, 25, 50, 75, 95, 99])
    return {
        "min": float(min(values)),
        "p01": float(q[0]),
        "p05": float(q[1]),
        "p25": float(q[2]),
        "median": float(q[3]),
        "p75": float(q[4]),
        "p95": float(q[5]),
        "p99": float(q[6]),
        "max": float(max(values)),
        "mean": round(float(np.mean(values)), 4),
    }


def compute_stats(rows: list[dict[str, str]], root: Path) -> dict[str, object]:
    parts = sorted({r["part"] for r in rows}, key=["I", "II", "III"].index)
    years = [r["year"] for r in rows]
    year_counts = Counter(years)
    labels_ok = [y for y in years if y.isdigit() and len(y) == 4]

    by_sha: dict[str, list[int]] = defaultdict(list)
    for i, r in enumerate(rows):
        by_sha[r["sha256"]].append(i)
    exact_groups = [g for g in by_sha.values() if len(g) > 1]

    hashes = [dhash(root / r["path"]) for r in rows]
    near = near_duplicate_pairs(hashes, NEAR_DUPLICATE_BITS)

    def pair_kind(i: int, j: int) -> str:
        a, b = rows[i], rows[j]
        if a["record_id"] == b["record_id"]:
            return "same_record"
        if a["volume"] == b["volume"]:
            return "same_volume"
        return "different_volume"

    near_kinds = Counter(pair_kind(i, j) for i, j, _ in near)
    near_conflicts = [
        {
            "a": rows[i]["image_id"],
            "b": rows[j]["image_id"],
            "years": [rows[i]["year"], rows[j]["year"]],
            "bits": d,
        }
        for i, j, d in near
        if rows[i]["year"] != rows[j]["year"]
    ]

    volumes = Counter(r["volume"] for r in rows)
    vol_parts: dict[str, set[str]] = defaultdict(set)
    vol_years: dict[str, set[str]] = defaultdict(set)
    vol_cities: dict[str, set[str]] = defaultdict(set)
    for r in rows:
        vol_parts[r["volume"]].add(r["part"])
        vol_years[r["volume"]].add(r["year"])
        vol_cities[r["volume"]].add(r["city"])
    records = Counter(r["record_id"] for r in rows)
    record_years: dict[str, set[str]] = defaultdict(set)
    for r in rows:
        record_years[r["record_id"]].add(r["year"])

    widths = [int(r["width"]) for r in rows]
    heights = [int(r["height"]) for r in rows]
    aspect = [w / h for w, h in zip(widths, heights, strict=True)]

    digit_pos = [Counter(y[k] for y in labels_ok) for k in range(4)]

    def official_check(part: str) -> dict[str, object]:
        y = [int(r["year"]) for r in rows if r["part"] == part]
        counts = Counter(y)
        top = max(counts.values())
        measured = (
            min(y),
            max(y),
            round(statistics.mean(y), 4),
            sorted(k for k, v in counts.items() if v == top),
            round(statistics.stdev(y), 4) if len(y) > 1 else 0.0,
        )
        return {"measured": measured, "official": OFFICIAL_STATS.get(part)}

    n_classes = len(year_counts)
    probs = np.array(list(year_counts.values())) / len(years)
    return {
        "images": len(rows),
        "unique_sha256": len(by_sha),
        "records": len(records),
        "records_with_two_images": sum(v == 2 for v in records.values()),
        "records_with_conflicting_years": sum(len(v) > 1 for v in record_years.values()),
        "by_part": {
            p: {
                "images": sum(r["part"] == p for r in rows),
                "records": len({r["record_id"] for r in rows if r["part"] == p}),
                "sides": dict(Counter(r["side"] for r in rows if r["part"] == p)),
                "volumes": len({r["volume"] for r in rows if r["part"] == p}),
                "cities": len({r["city"] for r in rows if r["part"] == p}),
                "year_range": [
                    min(int(r["year"]) for r in rows if r["part"] == p),
                    max(int(r["year"]) for r in rows if r["part"] == p),
                ],
                "official_check": official_check(p),
            }
            for p in parts
        },
        "missing_labels": len(years) - len(labels_ok),
        "year_classes": n_classes,
        "year_counts": dict(sorted(year_counts.items())),
        "imbalance": {
            "max_class": max(year_counts.values()),
            "min_class": min(year_counts.values()),
            "max_to_min_ratio": round(max(year_counts.values()) / min(year_counts.values()), 1),
            "classes_below_10_images": sum(v < 10 for v in year_counts.values()),
            "effective_classes_exp_entropy": round(
                float(np.exp(-(probs * np.log(probs)).sum())), 1
            ),
            "decades": dict(sorted(Counter(y[:3] + "0s" for y in labels_ok).items())),
        },
        "digit_by_position": [dict(sorted(c.items())) for c in digit_pos],
        "width": _summary(widths),
        "height": _summary(heights),
        "aspect_ratio": _summary(aspect),
        "modes": dict(Counter(r["mode"] for r in rows)),
        "formats": dict(Counter(r["format"] for r in rows)),
        "categories": dict(Counter(r["category"] for r in rows).most_common()),
        "notes": dict(Counter(r["note"] for r in rows if r["note"])),
        "cities": len({r["city"] for r in rows}),
        "city_counts": dict(Counter(r["city"] for r in rows).most_common()),
        "cities_in_multiple_parts": sorted(
            c
            for c in {r["city"] for r in rows}
            if len({r["part"] for r in rows if r["city"] == c}) > 1
        ),
        "exact_duplicate_groups": len(exact_groups),
        "exact_duplicate_label_conflicts": sum(
            len({rows[i]["year"] for i in g}) > 1 for g in exact_groups
        ),
        "near_duplicate_pairs": len(near),
        "near_duplicate_pairs_by_relation": dict(near_kinds),
        "near_duplicate_label_conflicts": near_conflicts[:50],
        "near_duplicate_label_conflict_count": len(near_conflicts),
        "volumes": len(volumes),
        "volumes_in_multiple_parts": sorted(v for v, ps in vol_parts.items() if len(ps) > 1),
        "images_per_volume": _summary(list(volumes.values())),
        "years_per_volume": _summary([len(v) for v in vol_years.values()]),
        "volumes_with_multiple_cities": sum(len(c) > 1 for c in vol_cities.values()),
        "largest_volumes": dict(volumes.most_common(10)),
    }


def plot_all(rows: list[dict[str, str]], stats: dict[str, object], out: Path) -> list[str]:
    plots = out / "plots"
    plots.mkdir(parents=True, exist_ok=True)
    made = []

    def save(fig: plt.Figure, name: str) -> None:
        fig.tight_layout()
        fig.savefig(plots / name, dpi=110)
        plt.close(fig)
        made.append(f"plots/{name}")

    parts = list(stats["by_part"])
    years = sorted({int(r["year"]) for r in rows})
    fig, ax = plt.subplots(figsize=(12, 4))
    bottom = np.zeros(len(years))
    for p in parts:
        c = Counter(int(r["year"]) for r in rows if r["part"] == p)
        v = np.array([c[y] for y in years])
        ax.bar(years, v, bottom=bottom, label=f"Part {p}", width=0.9)
        bottom += v
    ax.set(xlabel="Year (label)", ylabel="Images", title="Year distribution by part")
    ax.legend()
    save(fig, "year_distribution.png")

    fig, ax = plt.subplots(figsize=(6, 3.2))
    m = np.array(
        [[stats["digit_by_position"][k].get(str(d), 0) for d in range(10)] for k in range(4)]
    )
    im = ax.imshow(np.log10(m + 1), cmap="viridis", aspect="auto")
    for k in range(4):
        for d in range(10):
            ax.text(
                d,
                k,
                str(m[k, d]),
                ha="center",
                va="center",
                fontsize=7,
                color="w" if m[k, d] < m.max() / 2 else "k",
            )
    ax.set(
        xticks=range(10),
        yticks=range(4),
        yticklabels=["1st", "2nd", "3rd", "4th"],
        xlabel="Digit",
        title="Digit counts by position (colour: log10)",
    )
    fig.colorbar(im, ax=ax)
    save(fig, "digit_by_position.png")

    fig, axes = plt.subplots(1, 3, figsize=(13, 3.5))
    w = [int(r["width"]) for r in rows]
    h = [int(r["height"]) for r in rows]
    for p in parts:
        idx = [i for i, r in enumerate(rows) if r["part"] == p]
        axes[0].scatter([w[i] for i in idx], [h[i] for i in idx], s=3, alpha=0.4, label=f"Part {p}")
    axes[0].set(xlabel="Width (px)", ylabel="Height (px)", title="Image size")
    axes[0].legend(markerscale=4)
    axes[1].hist([wi / hi for wi, hi in zip(w, h, strict=True)], bins=60)
    axes[1].set(xlabel="Width / height", ylabel="Images", title="Aspect ratio")
    axes[2].hist(h, bins=60)
    axes[2].set(xlabel="Height (px)", ylabel="Images", title="Height")
    save(fig, "image_size.png")

    top = list(stats["city_counts"].items())[:30]
    fig, ax = plt.subplots(figsize=(8, 7))
    ax.barh([c for c, _ in reversed(top)], [n for _, n in reversed(top)])
    ax.set(xlabel="Images", title=f"Top 30 of {stats['cities']} parishes (City column)")
    save(fig, "city_top30.png")

    fig, ax = plt.subplots(figsize=(7, 3.2))
    cats = stats["categories"]
    ax.bar(list(cats), list(cats.values()))
    ax.set(ylabel="Images", title="Record category")
    ax.tick_params(axis="x", rotation=20)
    save(fig, "categories.png")

    fig, ax = plt.subplots(figsize=(7, 3.2))
    vols = Counter(r["volume"] for r in rows)
    ax.hist(list(vols.values()), bins=50)
    ax.set(xlabel="Images per volume", ylabel="Volumes", title=f"{len(vols)} source volumes")
    save(fig, "images_per_volume.png")
    return made


def sample_grids(rows: list[dict[str, str]], root: Path, out: Path, seed: int = 0) -> list[str]:
    """Deterministic grids of real images with their labels."""
    samples = out / "samples"
    samples.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    made = []

    def grid(items: list[tuple[dict[str, str], str]], cols: int, name: str, title: str) -> None:
        n_rows = -(-len(items) // cols)
        fig, axes = plt.subplots(n_rows, cols, figsize=(cols * 2.6, n_rows * 1.5))
        for ax in np.atleast_1d(axes).flat:
            ax.axis("off")
        for ax, (r, caption) in zip(np.atleast_1d(axes).flat, items, strict=False):
            with Image.open(root / r["path"]) as im:
                ax.imshow(im.convert("RGB"))
            ax.set_title(caption, fontsize=7)
        fig.suptitle(title, fontsize=10)
        fig.tight_layout()
        fig.savefig(samples / name, dpi=110)
        plt.close(fig)
        made.append(f"samples/{name}")

    for p in sorted({r["part"] for r in rows}):
        pool = [r for r in rows if r["part"] == p]
        pick = rng.sample(pool, min(24, len(pool)))
        grid(
            [(r, f"{r['year']} | {r['side']} | {r['image_id'].rsplit('_', 1)[-1]}") for r in pick],
            6,
            f"part_{p}_random.png",
            f"Part {p}: random images with labels (seed {seed})",
        )

    by_record: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in rows:
        by_record[r["record_id"]].append(r)
    pairs = [sorted(v, key=lambda r: r["side"]) for v in by_record.values() if len(v) == 2]
    items = []
    for left, right in rng.sample(pairs, min(10, len(pairs))):
        items += [
            (left, f"{left['record_id']} left: {left['year']}"),
            (right, f"{right['record_id']} right: {right['year']}"),
        ]
    if items:
        grid(items, 4, "left_right_pairs.png", "Image_Left vs Image_Right of the same record")

    years = sorted({r["year"] for r in rows})
    rare = sorted(years, key=lambda y: sum(r["year"] == y for r in rows))[:12]
    grid(
        [(next(r for r in rows if r["year"] == y), f"{y} (rare)") for y in rare],
        6,
        "rare_years.png",
        "One image of each of the 12 rarest years",
    )
    return made


def write_report(stats: dict[str, object], plots: list[str], samples: list[str], out: Path) -> str:
    s, imb = stats, stats["imbalance"]
    lines = [
        "# ARDIS date strings: exploratory analysis",
        "",
        "## Parts",
        "",
        "| Part | Images | Records | Sides | Volumes | Parishes | Years "
        "| Official [min max mean mode std] | Measured |",
        "|---|---:|---:|---|---:|---:|---|---|---|",
    ]
    for p, d in s["by_part"].items():
        oc, (y0, y1) = d["official_check"], d["year_range"]
        cells = [p, d["images"], d["records"], d["sides"], d["volumes"], d["cities"]]
        cells += [f"{y0}-{y1}", list(oc["official"] or []), list(oc["measured"])]
        lines.append("| " + " | ".join(str(c) for c in cells) + " |")
    facts = {
        "Overview": [
            ("Images", s["images"]),
            ("Unique images (SHA-256)", s["unique_sha256"]),
            ("Metadata records", s["records"]),
            ("Records with two images (left + right)", s["records_with_two_images"]),
            ("Source volumes", s["volumes"]),
            ("Parishes (City column)", s["cities"]),
        ],
        "Labels": [
            ("Missing or malformed labels", s["missing_labels"]),
            ("Records whose images carry different years", s["records_with_conflicting_years"]),
            ("Year classes", s["year_classes"]),
            ("Largest / smallest class", f"{imb['max_class']} / {imb['min_class']}"),
            ("Years with fewer than 10 images", imb["classes_below_10_images"]),
            ("Effective number of classes (exp entropy)", imb["effective_classes_exp_entropy"]),
            ("Decades", imb["decades"]),
            ("Digit counts by position", s["digit_by_position"]),
            ("Categories", s["categories"]),
            ("Notes column (Part III)", s["notes"]),
        ],
        "Images": [
            ("Modes", s["modes"]),
            ("Formats", s["formats"]),
            ("Width px", s["width"]),
            ("Height px", s["height"]),
            ("Aspect ratio (w/h)", s["aspect_ratio"]),
        ],
        "Duplicates and leakage": [
            ("Exact duplicate groups (SHA-256)", s["exact_duplicate_groups"]),
            ("Exact duplicates with conflicting labels", s["exact_duplicate_label_conflicts"]),
            (
                f"Near-duplicate pairs (dHash <= {NEAR_DUPLICATE_BITS}/64 bits)",
                s["near_duplicate_pairs"],
            ),
            ("Near-duplicate pairs by relation", s["near_duplicate_pairs_by_relation"]),
            (
                "Near-duplicate pairs with different labels",
                s["near_duplicate_label_conflict_count"],
            ),
            ("Volumes in more than one part", s["volumes_in_multiple_parts"]),
            ("Parishes in more than one part", len(s["cities_in_multiple_parts"])),
            ("Images per volume", s["images_per_volume"]),
            ("Distinct years per volume", s["years_per_volume"]),
        ],
    }
    for title, items in facts.items():
        lines += ["", f"## {title}", ""]
        lines += [f"- {label}: {value}" for label, value in items]
    lines += ["", "## Figures", "", *[f"- `{p}`" for p in plots + samples], ""]
    text = "\n".join(lines)
    (out / "report.md").write_text(text, encoding="utf-8", newline="\n")
    return text


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path("data/ardis"))
    parser.add_argument("--out", type=Path, default=None, help="default: <root>/report")
    parser.add_argument("--no-samples", action="store_true", help="skip image sample grids")
    args = parser.parse_args(argv)
    out = args.out or args.root / "report"
    out.mkdir(parents=True, exist_ok=True)
    rows = load_manifest(args.root / "manifest.csv")
    stats = compute_stats(rows, args.root)
    # Image ids with labels are a dataset derivative (no redistribution): keep them out of the
    # aggregate stats.json that CI uploads by default.
    conflicts = stats.pop("near_duplicate_label_conflicts")
    (out / "near_duplicate_conflicts.json").write_text(
        json.dumps(conflicts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (out / "stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    plots = plot_all(rows, stats, out)
    samples = [] if args.no_samples else sample_grids(rows, args.root, out)
    write_report(stats, plots, samples, out)
    print(f"report: {(out / 'report.md').as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
