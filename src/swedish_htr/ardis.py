"""ARDIS date-string dataset: download, validation, extraction and manifest.

Source: https://github.com/ardisdataset/ARDIS (pinned commit below). Licence terms:
research use only, no redistribution, cite Kusetogullari et al. 2019 (docs/datasets/ardis.md).

Usage:
    uv run python -m swedish_htr.ardis --root data/ardis

Idempotent: verified archives are not downloaded again, verified extractions are not
redone, and the manifest is rebuilt deterministically from the extracted files.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import shutil
import sys
import urllib.parse
import urllib.request
import zipfile
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath

import openpyxl
from PIL import Image

SOURCE_REPO = "ardisdataset/ARDIS"
SOURCE_COMMIT = "71dc5acbc7a59309b262864a8aacfa3aee6649c9"  # branch Updates-Date-String
RAW_URL = "https://raw.githubusercontent.com/{repo}/{commit}/{name}"


@dataclass(frozen=True)
class Archive:
    part: str
    name: str
    size: int
    git_blob_sha1: str  # as listed by the GitHub contents API for SOURCE_COMMIT
    expected_images: int  # stated on the official dataset page


ARCHIVES = (
    Archive(
        "I", "Date Strings Part I.zip", 18962345, "90e8ab899a76e42803f92b6b5ebf6e10cb95d71a", 3977
    ),
    Archive(
        "II", "Date Strings Part II.zip", 16503997, "7cdd1c08e404212e647e5ee3525494931a5519ec", 4503
    ),
    Archive(
        "III",
        "Date Strings Part III.zip",
        6196829,
        "b350ee1f1fa280b7ef859b604faac22f9c915520",
        1520,
    ),
)

MANIFEST_FIELDS = (
    "image_id",
    "path",
    "part",
    "record_id",
    "side",
    "year",
    "city",
    "category",
    "note",
    "volume",
    "source_xlsx",
    "source_row",
    "source_column",
    "city_raw",
    "category_raw",
    "sha256",
    "bytes",
    "width",
    "height",
    "mode",
    "format",
)

# Image names carry an optional tool prefix ("T_", "DateLocated_") before the
# Arkiv Digital reference "v<volume>.b<image>[.s<page>]".
REFERENCE_RE = re.compile(r"(v\d+[a-z]?)\.b\d+[a-z]?(?:\.s\d+[a-z]?)?$")


class DataError(RuntimeError):
    """The source data does not match what the pipeline verified before."""


def git_blob_sha1(path: Path) -> str:
    """SHA-1 of the file as a Git blob, comparable with GitHub's content SHA."""
    h = hashlib.sha1(f"blob {path.stat().st_size}\0".encode())
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def archive_ok(path: Path, archive: Archive) -> bool:
    return (
        path.is_file()
        and path.stat().st_size == archive.size
        and git_blob_sha1(path) == archive.git_blob_sha1
    )


def download(raw_dir: Path, archives: tuple[Archive, ...] = ARCHIVES) -> list[Path]:
    """Download each archive unless a verified copy exists. Fails on any mismatch."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for archive in archives:
        dest = raw_dir / archive.name
        if archive_ok(dest, archive):
            print(f"verified (cached): {archive.name}")
        else:
            url = RAW_URL.format(
                repo=SOURCE_REPO, commit=SOURCE_COMMIT, name=urllib.parse.quote(archive.name)
            )
            tmp = dest.with_suffix(".part")
            print(f"downloading: {url}")
            with urllib.request.urlopen(url, timeout=120) as resp, tmp.open("wb") as out:
                shutil.copyfileobj(resp, out)
            if not archive_ok(tmp, archive):
                got = (tmp.stat().st_size, git_blob_sha1(tmp))
                tmp.unlink()
                raise DataError(
                    f"{archive.name}: size/blob SHA-1 {got} != "
                    f"({archive.size}, {archive.git_blob_sha1})"
                )
            tmp.replace(dest)
            print(f"verified (downloaded): {archive.name}")
        paths.append(dest)
    return paths


def _safe_members(zf: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    members = []
    for info in zf.infolist():
        p = PurePosixPath(info.filename)
        if p.is_absolute() or ".." in p.parts or "\\" in info.filename:
            raise DataError(f"unsafe path in archive: {info.filename!r}")
        members.append(info)
    return members


def extract(zip_path: Path, archive: Archive, dest_root: Path) -> Path:
    """Extract an archive to dest_root/Part <n>/; skip if already extracted from the same bytes."""
    out = dest_root / f"Part {archive.part}"
    marker = out / ".extracted.json"
    if (
        marker.is_file()
        and json.loads(marker.read_text())["git_blob_sha1"] == archive.git_blob_sha1
    ):
        return out
    if out.exists():
        shutil.rmtree(out)
    with zipfile.ZipFile(zip_path) as zf:
        bad = zf.testzip()
        if bad is not None:
            raise DataError(f"{zip_path.name}: CRC error in {bad}")
        members = _safe_members(zf)
        out.mkdir(parents=True)
        for info in members:
            if info.is_dir():
                continue
            # Archives hold "Part X/<image>.jpg" and "Part X.xlsx"; flatten both into out/.
            target = out / PurePosixPath(info.filename).name
            with zf.open(info) as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst)
    marker.write_text(json.dumps({"git_blob_sha1": archive.git_blob_sha1}) + "\n")
    return out


def repair_mojibake(text: str) -> str:
    """Undo UTF-8 bytes that were decoded as ISO-8859-2 (seen in Part II.xlsx: 'DĂśda').

    Correct text does not survive the round trip (its ISO-8859-2 bytes are not valid
    UTF-8, or it is pure ASCII and unchanged), so it is returned as is.
    """
    try:
        fixed = text.encode("iso-8859-2").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return text
    return fixed


@dataclass
class Reference:
    image_id: str
    part: str
    record_id: str
    side: str
    year: str
    city: str
    category: str
    note: str
    city_raw: str
    category_raw: str
    source_xlsx: str
    source_row: int
    source_column: str


def _cell(value: object) -> str:
    return "" if value is None else str(value).strip()


def parse_metadata(xlsx: bytes, part: str, source_name: str) -> list[Reference]:
    """Read one row per record; emit one Reference per image named in the row.

    Two schemas exist (verified 2026-12-21):
      Parts I, II: Image_Left, Image_Right, City, Date, Category
      Part III:    Image_name, City, Date, Category, <unnamed note column>
    """
    ws = openpyxl.load_workbook(io.BytesIO(xlsx), read_only=True, data_only=True).worksheets[0]
    rows = ws.iter_rows(values_only=True)
    header = [_cell(h) for h in next(rows)]
    if header[:5] == ["Image_Left", "Image_Right", "City", "Date", "Category"]:
        image_cols = {0: "left", 1: "right"}
        city_i, date_i, cat_i, note_i = 2, 3, 4, None
    elif header[:4] == ["Image_name", "City", "Date", "Category"]:
        image_cols = {0: "single"}
        city_i, date_i, cat_i, note_i = 1, 2, 3, 4
    else:
        raise DataError(f"{source_name}: unknown header {header}")
    refs = []
    for row_no, row in enumerate(rows, start=2):
        if all(v is None for v in row):
            continue
        city_raw, cat_raw = _cell(row[city_i]), _cell(row[cat_i])
        for col, side in image_cols.items():
            name = _cell(row[col])
            if not name:
                continue
            refs.append(
                Reference(
                    image_id=name,
                    part=part,
                    record_id=f"{part}-{row_no:05d}",
                    side=side,
                    year=_cell(row[date_i]),
                    city=repair_mojibake(city_raw),
                    category=repair_mojibake(cat_raw),
                    note=_cell(row[note_i]) if note_i is not None and note_i < len(row) else "",
                    city_raw=city_raw,
                    category_raw=cat_raw,
                    source_xlsx=source_name,
                    source_row=row_no,
                    source_column=header[col],
                )
            )
    return refs


def volume_of(image_id: str) -> str:
    m = REFERENCE_RE.search(image_id)
    return m.group(1) if m else ""


def inspect_image(path: Path) -> dict[str, object]:
    """Decode the whole image; raise DataError if it is unreadable or truncated."""
    try:
        with Image.open(path) as im:
            im.load()
            return {"width": im.width, "height": im.height, "mode": im.mode, "format": im.format}
    except (OSError, SyntaxError) as e:
        raise DataError(f"{path.name}: {e}") from e


def build_manifest(
    root: Path, archives: tuple[Archive, ...] = ARCHIVES
) -> tuple[list[dict[str, object]], dict[str, object]]:
    """Join metadata references to extracted images. Returns (manifest rows, quality report)."""
    rows: list[dict[str, object]] = []
    parts = {}
    for archive in archives:
        folder = root / "extracted" / f"Part {archive.part}"
        xlsx_name = f"Part {archive.part}.xlsx"
        refs = parse_metadata((folder / xlsx_name).read_bytes(), archive.part, xlsx_name)
        images = {p.stem: p for p in folder.iterdir() if p.suffix.lower() == ".jpg"}
        ref_counts = Counter(r.image_id for r in refs)
        by_id = {r.image_id: r for r in refs}
        corrupt = []
        for image_id in sorted(set(by_id) & set(images)):
            ref, path = by_id[image_id], images[image_id]
            try:
                props = inspect_image(path)
            except DataError as e:
                corrupt.append(str(e))
                continue
            row = asdict(ref)
            row.update(
                path=path.relative_to(root).as_posix(),
                volume=volume_of(image_id),
                sha256=sha256_file(path),
                bytes=path.stat().st_size,
                **props,
            )
            rows.append({k: row[k] for k in MANIFEST_FIELDS})
        records = {r.record_id for r in refs}
        parts[archive.part] = {
            "sides": [c for c in ("left", "right", "single") if any(r.side == c for r in refs)],
            "records": len(records),
            "references": len(refs),
            "images_in_archive": len(images),
            "expected_images": archive.expected_images,
            "manifest_rows": sum(r["part"] == archive.part for r in rows),
            "references_without_image": sorted(set(by_id) - set(images)),
            "images_without_reference": sorted(set(images) - set(by_id)),
            "duplicate_references": sorted(k for k, v in ref_counts.items() if v > 1),
            "invalid_years": sorted(
                {r.year for r in refs if not (r.year.isdigit() and len(r.year) == 4)}
            ),
            "missing_city": sum(not r.city for r in refs),
            "missing_category": sum(not r.category for r in refs),
            "repaired_text": sorted(
                {
                    f"{raw} -> {fix}"
                    for r in refs
                    for raw, fix in ((r.city_raw, r.city), (r.category_raw, r.category))
                    if raw != fix
                }
            ),
            "unparsed_volume": sorted(i for i in by_id if not volume_of(i)),
            "corrupt_images": corrupt,
        }
    rows.sort(key=lambda r: (r["part"], r["image_id"]))
    report = {
        "source": {
            "repository": f"https://github.com/{SOURCE_REPO}",
            "commit": SOURCE_COMMIT,
            "archives": [
                {
                    "name": a.name,
                    "size": a.size,
                    "git_blob_sha1": a.git_blob_sha1,
                    "sha256": sha256_file(root / "raw" / a.name)
                    if (root / "raw" / a.name).is_file()
                    else None,
                }
                for a in archives
            ],
        },
        "parts": parts,
        "manifest_rows": len(rows),
    }
    report["ok"] = all(
        p["manifest_rows"] == p["images_in_archive"] == p["expected_images"]
        and not (
            p["references_without_image"]
            or p["images_without_reference"]
            or p["duplicate_references"]
            or p["invalid_years"]
            or p["corrupt_images"]
        )
        for p in parts.values()
    )
    return rows, report


def write_manifest(rows: list[dict[str, object]], path: Path) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=MANIFEST_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def run(
    root: Path, *, archives: tuple[Archive, ...] = ARCHIVES, skip_download: bool = False
) -> dict[str, object]:
    archives_paths = (
        [root / "raw" / a.name for a in archives]
        if skip_download
        else download(root / "raw", archives)
    )
    for path, archive in zip(archives_paths, archives, strict=True):
        if not archive_ok(path, archive):
            raise DataError(f"{path}: missing or does not match the pinned archive")
        extract(path, archive, root / "extracted")
    rows, report = build_manifest(root, archives)
    write_manifest(rows, root / "manifest.csv")
    report["manifest_sha256"] = sha256_file(root / "manifest.csv")
    (root / "ingest_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path("data/ardis"))
    parser.add_argument("--skip-download", action="store_true", help="use archives in <root>/raw")
    args = parser.parse_args(argv)
    report = run(args.root, skip_download=args.skip_download)
    for part, p in report["parts"].items():
        print(
            f"Part {part}: {p['records']} records, {p['references']} references, "
            f"{p['images_in_archive']} images, {p['manifest_rows']} manifest rows, "
            f"{len(p['references_without_image'])} refs w/o image, "
            f"{len(p['images_without_reference'])} images w/o ref, "
            f"{len(p['corrupt_images'])} corrupt"
        )
    print(f"manifest: {report['manifest_rows']} rows, ok={report['ok']}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
