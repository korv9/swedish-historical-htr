"""Versioned, group-disjoint splits of the ARDIS manifest (Sprint 1.2).

Split unit: the connected component of volumes and parishes (two volumes are in the
same group when they share a parish, and a parish is in the group of every volume that
names it). This is stricter than grouping by volume: concurrent birth, marriage and
death books of one parish (likely one writer) never straddle a split. It is a writer
*proxy* only; ARDIS has no writer ids, so writer independence is not established.

The committed split file holds group ids (archive volume references), the seed, the
manifest hash and expected counts. It holds no per-image list and no labels; the
per-image split is rebuilt from the local manifest and checked against those counts.

Schemes:
- ``grouped``: 70/15/15 by image count, balanced per part.
- ``cross_part``: test = every Part III image; train/val (85/15) = Part I/II images of
  groups that share no group with Part III. Part I/II images of groups that touch
  Part III are excluded and counted.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

from swedish_htr.ardis import sha256_file

SPLITS = ("train", "val", "test")
PARTS = ("I", "II", "III")
EXCLUDED = "excluded"


class SplitError(RuntimeError):
    """The split file does not match the local manifest."""


def read_manifest(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def parish_groups(rows: list[dict[str, str]]) -> dict[str, str]:
    """Map every volume to its group id: the smallest volume id in its component."""
    parent: dict[str, str] = {}

    def find(x: str) -> str:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for row in rows:
        a, b = find("v:" + row["volume"]), find("c:" + row["city"])
        if a != b:
            parent[max(a, b)] = min(a, b)
    members: dict[str, list[str]] = defaultdict(list)
    for node in list(parent):
        if node.startswith("v:"):
            members[find(node)].append(node[2:])
    return {vol: min(vols) for vols in members.values() for vol in vols}


def _group_sizes(rows: list[dict[str, str]], group_of: dict[str, str]) -> dict[str, Counter]:
    sizes: dict[str, Counter] = defaultdict(Counter)
    for row in rows:
        sizes[group_of[row["volume"]]][row["part"]] += 1
    return sizes


def _assign(sizes: dict[str, Counter], fractions: dict[str, float], seed: int) -> dict[str, str]:
    """Greedy, seeded assignment of whole groups to splits, balancing every part.

    Groups are visited largest first (seeded shuffle breaks ties); each goes to the split
    whose remaining per-part quota it fills best.
    """
    totals: Counter = Counter()
    for c in sizes.values():
        totals.update(c)
    target = {s: {p: fractions[s] * totals[p] for p in totals} for s in fractions}
    have = {s: Counter() for s in fractions}
    order = sorted(sizes)
    random.Random(seed).shuffle(order)
    order.sort(key=lambda g: -sum(sizes[g].values()))
    out = {}
    for g in order:

        def need(s: str, g: str = g) -> float:
            return sum(
                n * (target[s][p] - have[s][p]) / max(totals[p], 1) for p, n in sizes[g].items()
            )

        best = max(fractions, key=need)
        out[g] = best
        have[best].update(sizes[g])
    return out


def build(rows: list[dict[str, str]], seed: int) -> dict[str, object]:
    group_of = parish_groups(rows)
    sizes = _group_sizes(rows, group_of)
    grouped = _assign(sizes, {"train": 0.70, "val": 0.15, "test": 0.15}, seed)
    touching = sorted(g for g, c in sizes.items() if c["III"])
    free = {g: c for g, c in sizes.items() if not c["III"]}
    cross = _assign(free, {"train": 0.85, "val": 0.15}, seed)
    spec: dict[str, object] = {
        "unit": "volume-parish connected component (writer proxy, not writer ids)",
        "seed": seed,
        "groups": len(sizes),
        "schemes": {
            "grouped": {"assignment": dict(sorted(grouped.items()))},
            "cross_part": {
                "assignment": dict(sorted(cross.items())),
                "groups_touching_part_iii": touching,
            },
        },
    }
    for scheme in spec["schemes"].values():  # type: ignore[union-attr]
        scheme["counts"] = counts(rows, assign_rows(rows, spec, _name_of(spec, scheme)))
    return spec


def _name_of(spec: dict, scheme: dict) -> str:
    return next(k for k, v in spec["schemes"].items() if v is scheme)


def assign_rows(rows: list[dict[str, str]], spec: dict, scheme: str) -> list[str]:
    """Split name (or ``excluded``) for every manifest row, in manifest order."""
    group_of = parish_groups(rows)
    s = spec["schemes"][scheme]
    out = []
    for row in rows:
        g = group_of[row["volume"]]
        if scheme == "cross_part":
            if row["part"] == "III":
                out.append("test")
            elif g in s["groups_touching_part_iii"]:
                out.append(EXCLUDED)
            else:
                out.append(s["assignment"][g])
        else:
            if g not in s["assignment"]:
                raise SplitError(f"group {g} of volume {row['volume']} is not in the split")
            out.append(s["assignment"][g])
    return out


def counts(rows: list[dict[str, str]], labels: list[str]) -> dict[str, dict[str, int]]:
    out: dict[str, Counter] = defaultdict(Counter)
    for row, split in zip(rows, labels, strict=True):
        out[split][row["part"]] += 1
    return {s: dict(sorted(c.items())) for s, c in sorted(out.items())}


def load(split_file: Path, manifest: Path, scheme: str) -> tuple[list[dict[str, str]], list[str]]:
    """Rebuild the per-image split and fail loudly if it differs from the committed one."""
    spec = json.loads(split_file.read_text(encoding="utf-8"))
    digest = sha256_file(manifest)
    if digest != spec["manifest_sha256"]:
        raise SplitError(
            f"manifest {manifest} has sha256 {digest}, split {spec['version']} expects "
            f"{spec['manifest_sha256']}; re-run ingestion or create a new split version"
        )
    rows = read_manifest(manifest)
    labels = assign_rows(rows, spec, scheme)
    got = counts(rows, labels)
    if got != spec["schemes"][scheme]["counts"]:
        raise SplitError(f"split counts {got} differ from {spec['schemes'][scheme]['counts']}")
    return rows, labels


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Create a versioned ARDIS split file.")
    ap.add_argument("--manifest", type=Path, default=Path("data/ardis/manifest.csv"))
    ap.add_argument("--version", required=True, help="e.g. ardis-v1")
    ap.add_argument("--seed", type=int, default=20261222)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    if args.out.exists():
        raise SystemExit(f"{args.out} exists; split versions are immutable, pick a new version")
    rows = read_manifest(args.manifest)
    spec = {"version": args.version, "manifest_sha256": sha256_file(args.manifest)}
    spec.update(build(rows, args.seed))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(spec, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    for name, scheme in spec["schemes"].items():
        print(name, json.dumps(scheme["counts"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
