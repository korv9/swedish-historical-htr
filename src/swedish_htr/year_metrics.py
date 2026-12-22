"""Year-recognition baselines and metrics for four-digit ARDIS years (numpy only).

A prediction is four digits (one per head); it need not be a plausible year.
``digit error rate`` = wrong digits / (4 * images), i.e. CER for fixed-length strings.
"""

from __future__ import annotations

from collections import Counter

import numpy as np

FREQ_BINS = (("0 (unseen)", 0, 0), ("1-9", 1, 9), ("10-99", 10, 99), ("100+", 100, None))


def to_digits(years: np.ndarray) -> np.ndarray:
    years = np.asarray(years, dtype=np.int64)
    return np.stack([years // 10 ** (3 - i) % 10 for i in range(4)], axis=1)


def to_years(digits: np.ndarray) -> np.ndarray:
    return np.asarray(digits, dtype=np.int64) @ np.array([1000, 100, 10, 1])


def majority_year(train_years: np.ndarray) -> int:
    """Most frequent training year; ties go to the earliest year."""
    c = Counter(int(y) for y in train_years)
    return min(c, key=lambda y: (-c[y], y))


def majority_digits(train_years: np.ndarray) -> np.ndarray:
    """Most frequent training digit per position; ties go to the smaller digit."""
    d = to_digits(train_years)
    return np.array([np.bincount(d[:, i], minlength=10).argmax() for i in range(4)])


def baseline_predictions(train_years: np.ndarray, n: int) -> dict[str, np.ndarray]:
    return {
        "majority_year": np.tile(to_digits(np.array([majority_year(train_years)])), (n, 1)),
        "majority_digit_per_position": np.tile(majority_digits(train_years), (n, 1)),
    }


def _acc(mask: np.ndarray, sel: np.ndarray) -> dict[str, float | int | None]:
    n = int(sel.sum())
    return {"n": n, "exact_accuracy": float(mask[sel].mean()) if n else None}


def evaluate(
    true_years: np.ndarray,
    pred_digits: np.ndarray,
    train_years: np.ndarray,
    parts: np.ndarray,
) -> dict[str, object]:
    true_years = np.asarray(true_years, dtype=np.int64)
    parts = np.asarray(parts)
    t, p = to_digits(true_years), np.asarray(pred_digits, dtype=np.int64)
    ok = t == p
    exact = ok.all(axis=1)
    freq = Counter(int(y) for y in train_years)
    tf = np.array([freq.get(int(y), 0) for y in true_years])
    conf = np.zeros((4, 10, 10), dtype=np.int64)
    for i in range(4):
        np.add.at(conf[i], (t[:, i], p[:, i]), 1)
    decade = true_years // 10 * 10
    return {
        "n": len(true_years),
        "exact_accuracy": float(exact.mean()),
        "digit_error_rate": float(1 - ok.mean()),
        "per_position_accuracy": [float(x) for x in ok.mean(axis=0)],
        "last_two_accuracy": float(ok[:, 2:].all(axis=1).mean()),
        "by_train_frequency": {
            name: _acc(exact, (tf >= lo) & (tf <= (hi if hi is not None else tf.max())))
            for name, lo, hi in FREQ_BINS
        },
        "unseen_years": sorted({int(y) for y in true_years[tf == 0]}),
        "by_part": {str(k): _acc(exact, parts == k) for k in sorted(set(parts.tolist()))},
        "by_century": {
            "18xx": _acc(exact, true_years < 1900),
            "19xx": _acc(exact, true_years >= 1900),
        },
        "by_decade": {f"{d}s": _acc(exact, decade == d) for d in sorted(set(decade.tolist()))},
        "confusion": conf.tolist(),
    }
