"""ARDIS ingestion and exploration on small synthetic archives (no network, no real data)."""

import csv
import io
import json
import zipfile

import openpyxl
import pytest
from PIL import Image

from swedish_htr import ardis, ardis_explore

HEADER_LR = ["Image_Left", "Image_Right", "City", "Date", "Category"]
HEADER_SINGLE = ["Image_name", "City", "Date", "Category", None]


def _jpeg(seed: int) -> bytes:
    im = Image.new("RGB", (40 + seed, 20), (seed * 7 % 256, 100, 150))
    for x in range(0, 40 + seed, 3 + seed % 5):
        im.putpixel((x, 10), (0, 0, 0))
    buf = io.BytesIO()
    im.save(buf, "JPEG")
    return buf.getvalue()


def _xlsx(header, rows) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(header)
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def make_archive(raw_dir, part, header, rows, images, extra=None):
    """Write a zip laid out like the official ones; return its Archive description."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    path = raw_dir / f"Date Strings Part {part}.zip"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr(f"Part {part}/", "")
        zf.writestr(f"Part {part}.xlsx", _xlsx(header, rows))
        for i, name in enumerate(images):
            zf.writestr(f"Part {part}/{name}.jpg", _jpeg(i))
        for name, data in (extra or {}).items():
            zf.writestr(name, data)
    return ardis.Archive(
        part, path.name, path.stat().st_size, ardis.git_blob_sha1(path), len(images)
    )


@pytest.fixture
def dataset(tmp_path):
    raw = tmp_path / "raw"
    a1 = make_archive(
        raw,
        "I",
        HEADER_LR,
        [
            ["v1.b10.s1", "T_v1.b10.s1", "Alnö", 1902, "Födda"],
            ["v1.b20.s2", None, "Alnö", 1903, "Döda"],
        ],
        ["v1.b10.s1", "T_v1.b10.s1", "v1.b20.s2"],
    )
    a2 = make_archive(
        raw,
        "II",
        HEADER_LR,
        [["DateLocated_v2a.b5.s1", "v2a.b5.s1", "BjĂśrkvik", 1898, "DĂśda"]],
        ["DateLocated_v2a.b5.s1", "v2a.b5.s1"],
    )
    a3 = make_archive(
        raw,
        "III",
        HEADER_SINGLE,
        [["v3.b7", "Mo", 1939, "K", "Forts."]],
        ["v3.b7"],
    )
    return tmp_path, (a1, a2, a3)


def _manifest(root):
    with (root / "manifest.csv").open(encoding="utf-8", newline="") as f:
        return {r["image_id"]: r for r in csv.DictReader(f)}


def test_repair_mojibake():
    assert ardis.repair_mojibake("DĂśda") == "Döda"
    assert ardis.repair_mojibake("Ă\x84lghult") == "Älghult"
    assert ardis.repair_mojibake("Aringsås") == "Aringsås"  # already correct
    assert ardis.repair_mojibake("Vigda") == "Vigda"


def test_volume_of():
    assert ardis.volume_of("DateLocated_v115583a.b120.s6") == "v115583a"
    assert ardis.volume_of("T_v123456.b0010.s001") == "v123456"  # synthetic
    assert ardis.volume_of("v654321.b0020") == "v654321"
    assert ardis.volume_of("scan_001") == ""


def test_unknown_header_is_rejected():
    with pytest.raises(ardis.DataError, match="unknown header"):
        ardis.parse_metadata(_xlsx(["Name", "Year"], [["a", 1900]]), "X", "x.xlsx")


def test_end_to_end_mapping(dataset):
    root, archives = dataset
    report = ardis.run(root, archives=archives, skip_download=True)
    assert report["ok"], report
    m = _manifest(root)
    assert len(m) == 6
    # Left and right images of one row are one record with one label.
    left, right = m["v1.b10.s1"], m["T_v1.b10.s1"]
    assert (left["side"], right["side"]) == ("left", "right")
    assert left["record_id"] == right["record_id"] == "I-00002"
    assert left["year"] == right["year"] == "1902"
    assert left["source_column"] == "Image_Left" and right["source_column"] == "Image_Right"
    # Mojibake repaired, raw value preserved.
    r2 = m["v2a.b5.s1"]
    assert (r2["city"], r2["category"]) == ("Björkvik", "Döda")
    assert (r2["city_raw"], r2["category_raw"]) == ("BjĂśrkvik", "DĂśda")
    assert r2["volume"] == "v2a"
    # Part III schema: single image, note column kept.
    r3 = m["v3.b7"]
    assert (r3["side"], r3["year"], r3["category"], r3["note"]) == ("single", "1939", "K", "Forts.")
    assert report["parts"]["II"]["repaired_text"] == ["BjĂśrkvik -> Björkvik", "DĂśda -> Döda"]


def test_run_is_idempotent(dataset):
    root, archives = dataset
    ardis.run(root, archives=archives, skip_download=True)
    first = (root / "manifest.csv").read_bytes(), (root / "ingest_report.json").read_bytes()
    marker = root / "extracted" / "Part I" / ".extracted.json"
    mtime = marker.stat().st_mtime_ns
    ardis.run(root, archives=archives, skip_download=True)
    assert (
        (root / "manifest.csv").read_bytes(),
        (root / "ingest_report.json").read_bytes(),
    ) == first
    assert marker.stat().st_mtime_ns == mtime  # not extracted again


def test_unmatched_and_corrupt_are_reported(tmp_path):
    raw = tmp_path / "raw"
    archive = make_archive(
        raw,
        "I",
        HEADER_LR,
        [["v1.b1", "v1.b2", "A", 1900, "Vigda"], ["v1.b3", None, "A", 19, "Vigda"]],
        ["v1.b1", "v1.b9"],
        extra={"Part I/v1.b3.jpg": b"not a jpeg"},
    )
    report = ardis.run(tmp_path, archives=(archive,), skip_download=True)
    p = report["parts"]["I"]
    assert not report["ok"]
    assert p["references_without_image"] == ["v1.b2"]
    assert p["images_without_reference"] == ["v1.b9"]
    assert p["invalid_years"] == ["19"]
    assert len(p["corrupt_images"]) == 1 and "v1.b3" in p["corrupt_images"][0]
    assert set(_manifest(tmp_path)) == {"v1.b1"}


def test_tampered_archive_is_rejected(dataset):
    root, archives = dataset
    path = root / "raw" / archives[0].name
    path.write_bytes(b"X" + path.read_bytes()[1:])
    with pytest.raises(ardis.DataError, match="does not match"):
        ardis.run(root, archives=archives, skip_download=True)


def test_download_rejects_wrong_bytes(tmp_path, monkeypatch):
    archive = ardis.Archive("I", "Date Strings Part I.zip", 3, "0" * 40, 1)
    monkeypatch.setattr(ardis.urllib.request, "urlopen", lambda url, timeout: io.BytesIO(b"abc"))
    with pytest.raises(ardis.DataError, match="blob SHA-1"):
        ardis.download(tmp_path, (archive,))
    assert list(tmp_path.iterdir()) == []


def test_zip_slip_is_rejected(tmp_path):
    archive = make_archive(tmp_path / "raw", "I", HEADER_LR, [], [], extra={"../evil.jpg": b"x"})
    with pytest.raises(ardis.DataError, match="unsafe path"):
        ardis.extract(tmp_path / "raw" / archive.name, archive, tmp_path / "extracted")
    assert not (tmp_path / "evil.jpg").exists()


def test_near_duplicate_pairs():
    pairs = ardis_explore.near_duplicate_pairs([0b0, 0b1, 0b111111, 0b0], 1)
    assert pairs == [(0, 1, 1), (0, 3, 0), (1, 3, 1)]


def test_explore_report(dataset):
    root, archives = dataset
    ardis.run(root, archives=archives, skip_download=True)
    assert ardis_explore.main(["--root", str(root), "--out", str(root / "report")]) == 0
    stats = json.loads((root / "report" / "stats.json").read_text(encoding="utf-8"))
    assert stats["images"] == 6
    assert stats["records"] == 4
    assert stats["records_with_two_images"] == 2
    assert stats["records_with_conflicting_years"] == 0
    assert stats["year_counts"] == {"1898": 2, "1902": 2, "1903": 1, "1939": 1}
    assert stats["digit_by_position"][3] == {"2": 2, "3": 1, "8": 2, "9": 1}
    assert stats["volumes"] == 3
    assert "near_duplicate_label_conflicts" not in stats  # image ids stay out of CI uploads
    assert (root / "report" / "near_duplicate_conflicts.json").is_file()
    public = (root / "report" / "stats.json").read_text(encoding="utf-8") + (
        root / "report" / "report.md"
    ).read_text(encoding="utf-8")
    for image_id in ("v1.b10", "v1.b20", "v2a.b5", "v3.b7"):  # default CI upload set
        assert image_id not in public
    assert (root / "report" / "report.md").is_file()
    assert (root / "report" / "samples" / "left_right_pairs.png").is_file()
    assert len(list((root / "report" / "plots").glob("*.png"))) == 6
