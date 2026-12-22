"""Splits, baselines, metrics and the year CNN training loop on synthetic data."""

import csv
import json
from pathlib import Path

import numpy as np
import pytest
import torch
from PIL import Image

from swedish_htr import splits, year_cnn
from swedish_htr import year_metrics as ym
from swedish_htr.ardis import sha256_file

FIELDS = ["image_id", "path", "part", "record_id", "side", "year", "city", "volume"]


def make_dataset(root: Path, volumes: int = 24, per_volume: int = 4) -> tuple[Path, Path]:
    """Synthetic manifest + images + split file. Volume k is in parish k // 2."""
    rng = np.random.default_rng(0)
    (root / "img").mkdir(parents=True)
    rows = []
    for v in range(volumes):
        for j in range(per_volume):
            iid = f"v{v:03d}.b{j}"
            arr = rng.integers(0, 256, (30, 60), dtype=np.uint8)
            Image.fromarray(arr).save(root / "img" / f"{iid}.png")
            rows.append(
                {
                    "image_id": iid,
                    "path": f"img/{iid}.png",
                    "part": ("I", "II", "III")[v % 3],
                    "record_id": f"r{v}-{j}",
                    "side": "single",
                    "year": 1895 + (v + j) % 8,
                    "city": f"parish{v // 2}",
                    "volume": f"v{v:03d}",
                }
            )
    manifest = root / "manifest.csv"
    with manifest.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(rows)
    spec = {"version": "test-v1", "manifest_sha256": sha256_file(manifest)}
    spec.update(splits.build(splits.read_manifest(manifest), seed=3))
    split_file = root / "split.json"
    split_file.write_text(json.dumps(spec), encoding="utf-8")
    return manifest, split_file


def test_parish_groups_merge_volumes_sharing_a_parish():
    rows = [
        {"volume": "v2", "city": "A"},
        {"volume": "v1", "city": "A"},
        {"volume": "v1", "city": "B"},
        {"volume": "v3", "city": "B"},
        {"volume": "v4", "city": "C"},
    ]
    assert splits.parish_groups(rows) == {"v1": "v1", "v2": "v1", "v3": "v1", "v4": "v4"}


def test_splits_are_group_disjoint_and_reproducible(tmp_path):
    manifest, split_file = make_dataset(tmp_path)
    for scheme in ("grouped", "cross_part"):
        rows, labels = splits.load(split_file, manifest, scheme)
        by_parish: dict[str, set[str]] = {}
        for r, lab in zip(rows, labels, strict=True):
            by_parish.setdefault(r["city"], set()).add(lab)
            if scheme == "cross_part":
                assert (lab == "test") == (r["part"] == "III")
        assert all(len(s - {splits.EXCLUDED}) == 1 for s in by_parish.values())
    again = splits.build(splits.read_manifest(manifest), seed=3)
    assert again["schemes"] == json.loads(split_file.read_text())["schemes"]


def test_split_rejects_changed_manifest(tmp_path):
    manifest, split_file = make_dataset(tmp_path)
    manifest.write_text(manifest.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(splits.SplitError, match="sha256"):
        splits.load(split_file, manifest, "grouped")


def test_baselines_use_ties_and_training_years_only():
    train = np.array([1901, 1901, 1902, 1902, 1898])
    assert ym.majority_year(train) == 1901
    assert ym.majority_digits(train).tolist() == [1, 9, 0, 1]


def test_metrics_hand_computed():
    true = np.array([1901, 1899, 1955, 1901])
    pred = ym.to_digits(np.array([1901, 1909, 1955, 1902]))
    m = ym.evaluate(
        true, pred, train_years=np.array([1901] * 100 + [1899]), parts=np.array(list("ABAB"))
    )
    assert m["exact_accuracy"] == 0.5
    assert m["digit_error_rate"] == 3 / 16
    assert m["per_position_accuracy"] == [1.0, 0.75, 0.75, 0.75]
    assert m["last_two_accuracy"] == 0.5
    assert m["unseen_years"] == [1955]
    assert m["by_train_frequency"]["100+"] == {"n": 2, "exact_accuracy": 0.5}
    assert m["by_train_frequency"]["1-9"] == {"n": 1, "exact_accuracy": 0.0}
    assert m["by_part"]["A"] == {"n": 2, "exact_accuracy": 1.0}
    assert m["by_century"]["18xx"] == {"n": 1, "exact_accuracy": 0.0}
    assert m["confusion"][2][9][0] == 1  # true third digit 9 predicted as 0


def test_model_output_shape():
    out = year_cnn.YearCNN(0.3)(torch.zeros(2, 1, year_cnn.HEIGHT, year_cnn.WIDTH))
    assert out.shape == (2, 4, 10)


def config(split_file: Path, tmp_path: Path, **kw: object) -> year_cnn.Config:
    errors = tmp_path / "errors.csv"
    errors.write_text("image_id\nv000.b0\n", encoding="utf-8")
    base = {
        "split_file": str(split_file),
        "scheme": "grouped",
        "suspected_label_errors": str(errors),
        "seed": 5,
        "epochs": 2,
        "batch_size": 8,
        "lr": 1e-3,
        "weight_decay": 1e-4,
        "dropout": 0.3,
        "augment": True,
        "smoke_train_images": 8,
        "smoke_val_images": 4,
    }
    return year_cnn.Config(**{**base, **kw})


def test_resume_matches_uninterrupted_run(tmp_path, monkeypatch):
    _, split_file = make_dataset(tmp_path / "d")
    cfg = config(split_file, tmp_path)
    root = tmp_path / "d"
    year_cnn.train(cfg, root, tmp_path / "a")

    calls = {"n": 0}
    real_predict = year_cnn.predict

    def crash_in_epoch_two(model, images):
        calls["n"] += 1
        if calls["n"] == 2:
            raise KeyboardInterrupt
        return real_predict(model, images)

    monkeypatch.setattr(year_cnn, "predict", crash_in_epoch_two)
    with pytest.raises(KeyboardInterrupt):
        year_cnn.train(cfg, root, tmp_path / "b")
    monkeypatch.setattr(year_cnn, "predict", real_predict)
    with pytest.raises(year_cnn.RunError, match="--resume"):
        year_cnn.train(cfg, root, tmp_path / "b")
    year_cnn.train(cfg, root, tmp_path / "b", resume=True)

    a = torch.load(tmp_path / "a" / "last.pt", weights_only=False)["model"]
    b = torch.load(tmp_path / "b" / "last.pt", weights_only=False)["model"]
    assert all(torch.equal(a[k], b[k]) for k in a)
    ha = json.loads((tmp_path / "a" / "history.json").read_text())
    hb = json.loads((tmp_path / "b" / "history.json").read_text())
    assert [h["train_loss"] for h in ha] == [h["train_loss"] for h in hb]


def test_test_split_is_guarded(tmp_path):
    _, split_file = make_dataset(tmp_path / "d")
    cfg = config(split_file, tmp_path, epochs=1)
    root = tmp_path / "d"
    with pytest.raises(year_cnn.RunError, match="smoke"):
        year_cnn.train(cfg, root, tmp_path / "s", smoke=True, final_test=True)
    m = year_cnn.train(cfg, root, tmp_path / "r")
    assert "test" not in m and set(m["val"]) == {
        "model",
        "majority_year",
        "majority_digit_per_position",
    }
    m = year_cnn.train(cfg, root, tmp_path / "r", resume=True, final_test=True)
    assert m["test"]["model"]["n"] > 0
    assert (tmp_path / "r" / "plots" / "confusion_test.png").exists()
    with pytest.raises(year_cnn.RunError, match="already evaluated"):
        year_cnn.train(cfg, root, tmp_path / "r", resume=True, final_test=True)


def test_missing_suspected_list_skips_exclusion_metric(tmp_path):
    _, split_file = make_dataset(tmp_path / "d")
    cfg = config(split_file, tmp_path, epochs=1, suspected_label_errors=str(tmp_path / "none.csv"))
    m = year_cnn.train(cfg, tmp_path / "d", tmp_path / "r")
    assert "unavailable" in m["val"]["model"]["excluding_suspected_label_errors"]
    assert "not computed" in (tmp_path / "r" / "summary.md").read_text(encoding="utf-8")
