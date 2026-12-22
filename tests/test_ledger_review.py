"""Sprint 1.5 blind review: stratified sample, weighted estimates, reveal gating (synthetic)."""

from __future__ import annotations

import json

import pytest

from swedish_htr import ledger_review as lr


def _cells() -> list[dict]:
    cells = []
    for i in range(200):
        quality, content, status = "", "", "verified"
        if i % 10 == 0:
            content = "possible_second_entry"
        elif i % 10 == 1:
            status = "uncertain"
        elif i % 10 == 2:
            content = "truncated_top;possible_second_entry"  # overlap: first stratum wins
        elif i % 10 == 3:
            quality = "empty"
        cells.append(
            {
                "cell_id": f"x-f001-r{i:03d}-c04",
                "geometric_status": status,
                "quality_flags": quality,
                "content_flags": content,
            }
        )
    return cells


def test_sample_is_reproducible_stratified_and_weighted():
    cells = _cells()
    a, b = lr.stratified_sample(cells, 60), lr.stratified_sample(cells, 60)
    assert a == b and len(a) == 60
    assert not any("empty" in r["quality_flags"] for r in a)
    population = sum(1 for c in cells if "empty" not in c["quality_flags"])
    for r in a:
        assert r["inclusion_probability"] == pytest.approx(
            r["stratum_sample"] / r["stratum_size"], abs=1e-6
        )
    sizes = {r["stratum"]: r["stratum_size"] for r in a}
    assert sum(sizes.values()) == population  # every non-empty cell is in one stratum
    assert sizes["possible_second_entry"] == 40  # overlapping flags counted once
    assert sum(r["weight"] for r in a) == pytest.approx(population, rel=1e-6)


def test_weighted_estimate_reweights_strata():
    sample = [{"cell_id": f"a{i}", "stratum": "a", "stratum_size": 90} for i in range(10)] + [
        {"cell_id": f"b{i}", "stratum": "b", "stratum_size": 10} for i in range(10)
    ]
    outcome = {f"a{i}": True for i in range(10)} | {f"b{i}": False for i in range(10)}
    est = lr.weighted_estimate(sample, outcome)
    assert est["overall"]["share"] == pytest.approx(0.9)  # not the unweighted 0.5
    assert est["strata"]["a"]["share"] == 1.0
    lo, hi = est["strata"]["b"]["wilson_95"]
    assert lo == 0.0 and 0.2 < hi < 0.35


def test_year_is_revealed_only_after_the_assessment(tmp_path):
    sample = [{"cell_id": "c1", "stratum": "clean", "stratum_size": 1}]
    store = lr.ReviewStore(tmp_path / "log.jsonl", sample, {"c1": ["1851"]})
    with pytest.raises(PermissionError):
        store.reveal("R1", "c1")
    with pytest.raises(PermissionError):
        store.agree("R1", "c1", "agree")
    with pytest.raises(ValueError, match="transcription"):
        store.assess("R1", "c1", "correct_row", "", False, False)
    with pytest.raises(ValueError, match="reviewer"):
        store.assess("bad id!", "c1", "correct_row", "1851", False, False)
    assert store.assess("R1", "c1", "correct_row", "1857", False, False) == {
        "registered_years": ["1851"]
    }
    with pytest.raises(PermissionError):
        store.reveal("R2", "c1")  # another reviewer has not assessed it yet
    store.agree("R1", "c1", "disagree", "reads 1857")
    store.assess("R1", "c1", "cut_off", "1857", False, False)  # revision: appended, not replaced
    events = [json.loads(line) for line in (tmp_path / "log.jsonl").read_text().splitlines()]
    assert [e["type"] for e in events] == ["assessment", "agreement", "assessment"]
    assert all(e["time_utc"].endswith("+00:00") for e in events)
    assert store.next_cell("R1") is None and store.next_cell("R2") == "c1"
    rep = lr.report(sample, store.events())
    geo = rep["per_reviewer"]["R1"]["geometry_correct_row"]["overall"]["share"]
    assert geo == 0.0  # the latest assessment (cut_off) counts
