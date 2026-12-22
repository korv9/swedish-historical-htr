"""Sprint 1.2 baseline: a small CNN with four digit heads for ARDIS years (CPU only).

Usage:
    python -m swedish_htr.year_cnn --config configs/ardis_year_cnn.toml \
        --root data/ardis --run-dir runs/<name> [--smoke] [--resume] [--final-test]

Model selection uses the validation split only (best epoch by exact year accuracy).
Test images are not even loaded unless ``--final-test`` is given, and a run directory
refuses a second test evaluation. Labels are used as published; suspected annotation
errors are listed in a separate file and only reported as a sensitivity figure.
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import json
import math
import os
import platform
import random
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from torch import nn

from swedish_htr import splits, year_metrics
from swedish_htr.ardis import sha256_file

HEIGHT, WIDTH = 48, 128
EVAL_BATCH = 512


class RunError(RuntimeError):
    """The requested run would break reproducibility or test-split rules."""


@dataclasses.dataclass(frozen=True)
class Config:
    split_file: str
    scheme: str
    suspected_label_errors: str
    seed: int
    epochs: int
    batch_size: int
    lr: float
    weight_decay: float
    dropout: float
    augment: bool
    smoke_train_images: int
    smoke_val_images: int


def load_config(path: Path, **overrides: object) -> Config:
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    flat = {**raw["data"], **raw["train"], **{f"smoke_{k}": v for k, v in raw["smoke"].items()}}
    flat.update({k: v for k, v in overrides.items() if v is not None})
    return Config(**flat)


# --- data -------------------------------------------------------------------------------


def load_image(path: Path) -> np.ndarray:
    """Grayscale, aspect-preserving resize into HEIGHT x WIDTH, inverted (ink high, pad 0)."""
    with Image.open(path) as im:
        g = im.convert("L")
    w, h = g.size
    scale = min(HEIGHT / h, WIDTH / w)
    nw, nh = max(1, round(w * scale)), max(1, round(h * scale))
    canvas = Image.new("L", (WIDTH, HEIGHT), 255)
    canvas.paste(
        g.resize((nw, nh), Image.Resampling.BILINEAR), ((WIDTH - nw) // 2, (HEIGHT - nh) // 2)
    )
    return 255 - np.asarray(canvas, dtype=np.uint8)


def load_images(root: Path, rows: list[dict[str, str]]) -> torch.Tensor:
    return torch.from_numpy(np.stack([load_image(root / r["path"]) for r in rows])).unsqueeze(1)


def augment(x: torch.Tensor, gen: torch.Generator) -> torch.Tensor:
    """Small random rotation, scale, shift and contrast; x is float in [0, 1]."""
    n = x.shape[0]

    def u(scale: float) -> torch.Tensor:
        return (torch.rand(n, generator=gen) * 2 - 1) * scale

    ang, sc = u(math.radians(3)), 1 + u(0.08)
    c, s = torch.cos(ang) / sc, torch.sin(ang) / sc
    # Rotation expressed in normalized coordinates of a non-square image.
    theta = torch.stack(
        [
            torch.stack([c, -s * HEIGHT / WIDTH, u(0.06)], 1),
            torch.stack([s * WIDTH / HEIGHT, c, u(0.08)], 1),
        ],
        1,
    )
    grid = nn.functional.affine_grid(theta, list(x.shape), align_corners=False)
    x = nn.functional.grid_sample(x, grid, align_corners=False, padding_mode="zeros")
    return (x * (1 + u(0.2)).view(n, 1, 1, 1)).clamp(0, 1)


# --- model ------------------------------------------------------------------------------


class YearCNN(nn.Module):
    """Four conv blocks, horizontal pooling to 1x8, shared FC, four 10-way digit heads."""

    def __init__(self, dropout: float) -> None:
        super().__init__()

        def block(i: int, o: int, pool: bool) -> list[nn.Module]:
            layers = [nn.Conv2d(i, o, 3, padding=1, bias=False), nn.BatchNorm2d(o), nn.ReLU()]
            return [*layers, nn.MaxPool2d(2)] if pool else layers

        self.features = nn.Sequential(
            *block(1, 32, True),
            *block(32, 64, True),
            *block(64, 128, True),
            *block(128, 128, False),
            nn.AdaptiveAvgPool2d((1, 8)),
        )
        self.shared = nn.Sequential(
            nn.Flatten(), nn.Dropout(dropout), nn.Linear(1024, 256), nn.ReLU(), nn.Dropout(dropout)
        )
        # One Linear with 4 x 10 outputs is exactly four independent 10-way heads.
        self.heads = nn.Linear(256, 40)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.heads(self.shared(self.features(x))).view(-1, 4, 10)


def predict(model: YearCNN, images: torch.Tensor) -> np.ndarray:
    model.eval()
    out = []
    with torch.inference_mode():
        for i in range(0, len(images), EVAL_BATCH):
            out.append(model(images[i : i + EVAL_BATCH].float() / 255).argmax(-1))
    return torch.cat(out).numpy()


# --- run bookkeeping --------------------------------------------------------------------


def _git(*args: str) -> str:
    try:
        return subprocess.run(
            ["git", *args], capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError) as e:
        return f"unavailable ({e})"


def environment(manifest: Path, split_version: str) -> dict[str, object]:
    lock = Path("uv.lock")
    return {
        "git_commit": _git("rev-parse", "HEAD"),
        "git_dirty": bool(_git("status", "--porcelain", "--untracked-files=no")),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "processor": platform.processor(),
        "cpu_count": os.cpu_count(),
        "torch": torch.__version__,
        "torch_threads": torch.get_num_threads(),
        "numpy": np.__version__,
        "uv_lock_sha256": sha256_file(lock) if lock.exists() else None,
        "manifest_sha256": sha256_file(manifest),
        "split_version": split_version,
        "github_run_id": os.environ.get("GITHUB_RUN_ID"),
    }


def _save(obj: dict, path: Path) -> None:
    tmp = path.with_suffix(".tmp")
    torch.save(obj, tmp)
    tmp.replace(path)


def _write_json(path: Path, obj: object) -> None:
    path.write_text(json.dumps(obj, indent=1) + "\n", encoding="utf-8", newline="\n")


def _seed_everything(seed: int) -> torch.Generator:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.use_deterministic_algorithms(True)
    return torch.Generator().manual_seed(seed)


def _subsample(idx: list[int], n: int, seed: int) -> list[int]:
    return sorted(random.Random(seed).sample(idx, min(n, len(idx))))


# --- training ---------------------------------------------------------------------------


def train(
    cfg: Config,
    root: Path,
    run_dir: Path,
    *,
    smoke: bool = False,
    resume: bool = False,
    final_test: bool = False,
) -> dict[str, object]:
    if smoke and final_test:
        raise RunError("--final-test is not allowed with --smoke; the test split is evaluated once")
    if smoke:
        cfg = dataclasses.replace(cfg, epochs=1)
    manifest = root / "manifest.csv"
    split_file = Path(cfg.split_file)
    rows, labels = splits.load(split_file, manifest, cfg.scheme)
    split_version = json.loads(split_file.read_text(encoding="utf-8"))["version"]
    idx = {s: [i for i, lab in enumerate(labels) if lab == s] for s in splits.SPLITS}
    if smoke:
        idx["train"] = _subsample(idx["train"], cfg.smoke_train_images, cfg.seed)
        idx["val"] = _subsample(idx["val"], cfg.smoke_val_images, cfg.seed)

    run_dir.mkdir(parents=True, exist_ok=True)
    last, best = run_dir / "last.pt", run_dir / "best.pt"
    metrics_path = run_dir / "metrics.json"
    if last.exists() and not resume:
        raise RunError(f"{run_dir} already has a checkpoint; pass --resume or use a new run dir")
    if (
        final_test
        and metrics_path.exists()
        and "test" in json.loads(metrics_path.read_text(encoding="utf-8"))
    ):
        raise RunError(f"{run_dir} was already evaluated on the test split")

    gen = _seed_everything(cfg.seed)
    years = {s: np.array([int(rows[i]["year"]) for i in idx[s]]) for s in idx}
    data = {s: load_images(root, [rows[i] for i in idx[s]]) for s in ("train", "val")}
    targets = torch.from_numpy(year_metrics.to_digits(years["train"]))
    model = YearCNN(cfg.dropout)
    opt = torch.optim.AdamW(model.parameters(), lr=cfg.lr, weight_decay=cfg.weight_decay)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=cfg.epochs)
    state = {"epoch": 0, "best_val_exact": -1.0, "best_epoch": 0, "history": []}
    run_config = {**dataclasses.asdict(cfg), "smoke": smoke, "split_version": split_version}

    if resume and last.exists():
        ck = torch.load(last, weights_only=False)
        if ck["config"] != run_config:
            raise RunError(f"config differs from the checkpoint in {last}; use a new run dir")
        model.load_state_dict(ck["model"])
        opt.load_state_dict(ck["optimizer"])
        sched.load_state_dict(ck["scheduler"])
        gen.set_state(ck["generator"])
        torch.set_rng_state(ck["torch_rng"])
        state = ck["state"]
    else:
        _write_json(run_dir / "config.json", run_config)
        _write_json(run_dir / "environment.json", environment(manifest, split_version))

    loss_fn = nn.CrossEntropyLoss()
    n = len(targets)
    while state["epoch"] < cfg.epochs:
        t0 = time.perf_counter()
        model.train()
        total = 0.0
        perm = torch.randperm(n, generator=gen)
        for i in range(0, n, cfg.batch_size):
            b = perm[i : i + cfg.batch_size]
            x = data["train"][b].float() / 255
            if cfg.augment:
                x = augment(x, gen)
            # Sum of the four per-head cross-entropy losses.
            loss = 4 * loss_fn(model(x).reshape(-1, 10), targets[b].reshape(-1))
            opt.zero_grad()
            loss.backward()
            opt.step()
            total += loss.item() * len(b)
        sched.step()
        train_s = time.perf_counter() - t0
        val_pred = predict(model, data["val"])
        val_exact = float((year_metrics.to_years(val_pred) == years["val"]).mean())
        state["epoch"] += 1
        state["history"].append(
            {
                "epoch": state["epoch"],
                "train_loss": total / n,
                "val_exact_accuracy": val_exact,
                "train_seconds": train_s,
                "epoch_seconds": time.perf_counter() - t0,
            }
        )
        print(json.dumps(state["history"][-1]), flush=True)
        if val_exact > state["best_val_exact"]:
            state["best_val_exact"], state["best_epoch"] = val_exact, state["epoch"]
            _save(
                {"model": model.state_dict(), "epoch": state["epoch"], "config": run_config}, best
            )
        _save(
            {
                "model": model.state_dict(),
                "optimizer": opt.state_dict(),
                "scheduler": sched.state_dict(),
                "generator": gen.get_state(),
                "torch_rng": torch.get_rng_state(),
                "state": state,
                "config": run_config,
            },
            last,
        )
    _write_json(run_dir / "history.json", state["history"])

    # --- evaluation of the validation-selected checkpoint ---
    model.load_state_dict(torch.load(best, weights_only=False)["model"])
    if final_test:
        data["test"] = load_images(root, [rows[i] for i in idx["test"]])
    suspected = _suspected(Path(cfg.suspected_label_errors))
    metrics: dict[str, object] = {
        "selection": {
            "metric": "val exact_accuracy",
            **{k: state[k] for k in ("best_epoch", "best_val_exact")},
        },
        "parameters": sum(p.numel() for p in model.parameters()),
        "train_images": n,
        "train_seconds_total": sum(h["train_seconds"] for h in state["history"]),
    }
    for s in data:
        if s == "train":
            continue
        t = time.perf_counter()
        pred = predict(model, data[s])
        parts = np.array([rows[i]["part"] for i in idx[s]])
        keep = np.array([rows[i]["image_id"] not in (suspected or ()) for i in idx[s]])
        preds = {"model": pred, **year_metrics.baseline_predictions(years["train"], len(pred))}
        metrics[s] = {
            name: year_metrics.evaluate(years[s], p, years["train"], parts)
            for name, p in preds.items()
        }
        metrics[s]["model"]["excluding_suspected_label_errors"] = (
            {"unavailable": f"{cfg.suspected_label_errors} not found"}
            if suspected is None
            else {
                "n": int(keep.sum()),
                "exact_accuracy": float((year_metrics.to_years(pred) == years[s])[keep].mean()),
            }
        )
        metrics[s]["model"]["eval_seconds"] = time.perf_counter() - t
    _write_json(metrics_path, metrics)
    (run_dir / "summary.md").write_text(
        summary(metrics, run_config), encoding="utf-8", newline="\n"
    )
    plot(metrics, state["history"], run_dir / "plots")
    return metrics


def _suspected(path: Path) -> set[str] | None:
    """Image ids of suspected label errors, or None when the local (gitignored) list is absent."""
    if not path.exists():
        print(f"warning: {path} not found; exclusion metric skipped", file=sys.stderr, flush=True)
        return None
    with path.open(encoding="utf-8", newline="") as f:
        return {r["image_id"] for r in csv.DictReader(f)}


# --- reporting --------------------------------------------------------------------------


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{100 * x:.2f}"


def summary(metrics: dict, cfg: dict) -> str:
    sel = metrics["selection"]
    lines = [
        f"Config: split `{cfg['split_version']}` scheme `{cfg['scheme']}`, seed {cfg['seed']}, "
        f"{cfg['epochs']} epochs, batch {cfg['batch_size']}, smoke={cfg['smoke']}.",
        f"Train images {metrics['train_images']}, parameters {metrics['parameters']}, "
        f"training time {metrics['train_seconds_total']:.0f} s.",
        f"Selected epoch {sel['best_epoch']} by validation exact accuracy "
        f"({_pct(sel['best_val_exact'])} %). Labels as published.",
        "",
        "| Split | Predictor | n | Exact % | Digit error % | Pos 1-4 acc % | Last two % |",
        "|---|---|---:|---:|---:|---|---:|",
    ]
    for s in ("val", "test"):
        for name, m in metrics.get(s, {}).items():
            pos = " / ".join(_pct(a) for a in m["per_position_accuracy"])
            lines.append(
                f"| {s} | {name} | {m['n']} | {_pct(m['exact_accuracy'])} | "
                f"{_pct(m['digit_error_rate'])} | {pos} | {_pct(m['last_two_accuracy'])} |"
            )
    for s in ("val", "test"):
        if s not in metrics:
            continue
        m = metrics[s]["model"]
        groups = {**m["by_part"], **m["by_century"], **m["by_train_frequency"]}
        ex = m["excluding_suspected_label_errors"]
        lines += [
            "",
            f"Model on {s}, exact % (n): "
            + ", ".join(f"{k} {_pct(v['exact_accuracy'])} ({v['n']})" for k, v in groups.items()),
            f"Unseen years in {s}: {m['unseen_years'] or 'none'}. "
            "Excluding suspected label errors: "
            + (
                f"not computed ({ex['unavailable']})."
                if "unavailable" in ex
                else f"{_pct(ex['exact_accuracy'])} % (n={ex['n']})."
            ),
        ]
    if "test" not in metrics:
        lines += ["", "Test split not evaluated in this run."]
    return "\n".join(lines) + "\n"


def plot(metrics: dict, history: list[dict], out: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    out.mkdir(parents=True, exist_ok=True)
    ep = [h["epoch"] for h in history]
    fig, ax = plt.subplots(1, 2, figsize=(10, 3.5))
    ax[0].plot(ep, [h["train_loss"] for h in history])
    ax[0].set(xlabel="epoch", ylabel="train loss (sum of 4 heads)")
    ax[1].plot(ep, [h["val_exact_accuracy"] for h in history])
    ax[1].set(xlabel="epoch", ylabel="val exact year accuracy")
    fig.tight_layout()
    fig.savefig(out / "curves.png", dpi=120)
    plt.close(fig)
    for s in ("val", "test"):
        if s not in metrics:
            continue
        conf = np.array(metrics[s]["model"]["confusion"])
        fig, axes = plt.subplots(1, 4, figsize=(16, 4))
        for i, a in enumerate(axes):
            a.imshow(np.log1p(conf[i]), cmap="Blues")
            a.set(
                title=f"position {i + 1}",
                xlabel="predicted",
                ylabel="true",
                xticks=range(10),
                yticks=range(10),
            )
            for (r, c), v in np.ndenumerate(conf[i]):
                if v:
                    a.text(c, r, v, ha="center", va="center", fontsize=6)
        fig.suptitle(f"Digit confusion, model, {s} (log colour)")
        fig.tight_layout()
        fig.savefig(out / f"confusion_{s}.png", dpi=120)
        plt.close(fig)
        fig, ax = plt.subplots(figsize=(9, 3.5))
        names = list(metrics[s])
        bins = list(metrics[s]["model"]["by_train_frequency"])
        for j, name in enumerate(names):
            vals = [metrics[s][name]["by_train_frequency"][b]["exact_accuracy"] or 0 for b in bins]
            ax.bar(np.arange(len(bins)) + j * 0.27, vals, 0.27, label=name)
        ax.set(
            xticks=np.arange(len(bins)) + 0.27,
            xticklabels=bins,
            ylabel=f"exact accuracy ({s})",
            xlabel="training images of the true year",
        )
        ax.legend(fontsize=8)
        fig.tight_layout()
        fig.savefig(out / f"accuracy_by_frequency_{s}.png", dpi=120)
        plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", type=Path, default=Path("configs/ardis_year_cnn.toml"))
    ap.add_argument("--root", type=Path, default=Path("data/ardis"))
    ap.add_argument("--run-dir", type=Path, required=True)
    ap.add_argument("--epochs", type=int)
    ap.add_argument("--batch-size", type=int)
    ap.add_argument("--seed", type=int)
    ap.add_argument("--smoke", action="store_true", help="subset, 1 epoch")
    ap.add_argument("--resume", action="store_true", help="continue from <run-dir>/last.pt")
    ap.add_argument("--final-test", action="store_true", help="evaluate once on the test split")
    a = ap.parse_args(argv)
    cfg = load_config(a.config, epochs=a.epochs, batch_size=a.batch_size, seed=a.seed)
    train(cfg, a.root, a.run_dir, smoke=a.smoke, resume=a.resume, final_test=a.final_test)
    print((a.run_dir / "summary.md").read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
