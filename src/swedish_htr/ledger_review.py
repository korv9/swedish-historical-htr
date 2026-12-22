"""Sprint 1.5 blind review of birth-year crops (local only).

- `sample`: a reproducible stratified sample of v3 cells, with selection probabilities.
- `serve`: a localhost review page. The reviewer first judges the geometry (right row, cut
  off, wrong row) and transcribes the year or marks it illegible or empty, without seeing the
  register. The registered year is revealed only after that assessment is stored; the
  reviewer then records agreement separately. Every action is appended to a JSONL log with
  a pseudonymous reviewer id and a UTC timestamp; nothing is overwritten.
- `report`: weighted (Horvitz-Thompson / Hajek) estimates from the log.

The registered years come from the local SwedPop alignment and never leave this machine.
"""

from __future__ import annotations

import argparse
import csv
import functools
import json
import math
import random
import re
from collections import defaultdict
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import cv2
import numpy as np

from swedish_htr import ledger_pilot as lp
from swedish_htr import ledger_table as lt

# Strata in priority order: a cell with several flags belongs to the first that matches.
STRATA = (
    ("possible_second_entry", lambda c: "possible_second_entry" in c["content_flags"]),
    ("uncertain_geometry", lambda c: c["geometric_status"] != "verified"),
    ("truncated", lambda c: "truncated" in c["content_flags"]),
    ("struck_through", lambda c: "struck_through_line" in c["quality_flags"]),
    ("faint", lambda c: "faint_or_overflow" in c["quality_flags"]),
    ("clean", lambda c: True),
)
GEOMETRY = ("correct_row", "cut_off", "wrong_row", "unsure")
AGREEMENT = ("agree", "disagree", "unsure")
REVIEWER = re.compile(r"^[A-Za-z0-9_-]{1,32}$")


def stratum(cell: dict) -> str:
    return next(name for name, test in STRATA if test(cell))


def stratified_sample(cells: list[dict], n: int = 100, seed: int = 20261223) -> list[dict]:
    """Equal allocation over the strata (capped by stratum size; leftover goes to the largest
    strata), simple random sampling within each. Empty cells are excluded: there is no year
    to judge. Returns one row per sampled cell with N_h, n_h, inclusion probability and
    weight, plus every flag, so overlapping flags stay visible."""
    population = [c for c in cells if "empty" not in c["quality_flags"].split(";")]
    groups: dict[str, list[dict]] = defaultdict(list)
    for c in population:
        groups[stratum(c)].append(c)
    names = [s for s, _ in STRATA if groups[s]]
    alloc = dict.fromkeys(names, 0)
    left = min(n, len(population))
    while left:
        open_ = [s for s in names if alloc[s] < len(groups[s])]
        share = max(1, left // len(open_))
        for s in sorted(open_, key=lambda s: -len(groups[s])):
            take = min(share, len(groups[s]) - alloc[s], left)
            alloc[s] += take
            left -= take
            if not left:
                break
    rng = random.Random(seed)
    rows = []
    for s in names:
        members = sorted(groups[s], key=lambda c: c["cell_id"])
        for c in rng.sample(members, alloc[s]):
            p = alloc[s] / len(members)
            rows.append(
                {
                    "cell_id": c["cell_id"],
                    "stratum": s,
                    "stratum_size": len(members),
                    "stratum_sample": alloc[s],
                    "inclusion_probability": round(p, 6),
                    "weight": round(1 / p, 6),
                    "geometric_status": c["geometric_status"],
                    "quality_flags": c["quality_flags"],
                    "content_flags": c["content_flags"],
                }
            )
    rng.shuffle(rows)  # review order: strata interleaved
    return rows


def weighted_estimate(sample: list[dict], outcome: dict[str, bool]) -> dict:
    """Stratified estimate of the population share with outcome True, using only sampled
    cells that have an outcome. Per stratum: share and a Wilson 95 % interval. Overall: the
    stratum shares weighted by stratum size, with a stratified variance (finite-population
    corrected); strata without reviewed cells are reported and excluded from the total."""
    by: dict[str, list[bool]] = defaultdict(list)
    size: dict[str, int] = {}
    for r in sample:
        size[r["stratum"]] = int(r["stratum_size"])
        if r["cell_id"] in outcome:
            by[r["stratum"]].append(outcome[r["cell_id"]])
    strata = {}
    total_n = sum(size[s] for s in by)
    est = var = 0.0
    for s, n_h in size.items():
        ys = by.get(s, [])
        if not ys:
            strata[s] = {"population": n_h, "reviewed": 0}
            continue
        k, m = sum(ys), len(ys)
        p = k / m
        z = 1.96
        centre = (p + z * z / (2 * m)) / (1 + z * z / m)
        half = z * math.sqrt(p * (1 - p) / m + z * z / (4 * m * m)) / (1 + z * z / m)
        strata[s] = {
            "population": n_h,
            "reviewed": m,
            "share": round(p, 3),
            "wilson_95": [round(centre - half, 3), round(centre + half, 3)],
        }
        w = n_h / total_n
        est += w * p
        if m > 1:
            var += w * w * (1 - m / n_h) * (p * (1 - p) * m / (m - 1)) / m
    overall = None
    if total_n:
        se = math.sqrt(var)
        overall = {
            "share": round(est, 3),
            "approx_95": [round(max(0, est - 1.96 * se), 3), round(min(1, est + 1.96 * se), 3)],
            "population_covered": total_n,
        }
    return {"strata": strata, "overall": overall}


class ReviewStore:
    """Append-only review log. An assessment must exist before the reveal is allowed."""

    def __init__(self, log: Path, sample: list[dict], registered: dict[str, list[str]]) -> None:
        self.log = log
        self.sample = {r["cell_id"]: r for r in sample}
        self.order = [r["cell_id"] for r in sample]
        self.registered = registered
        log.parent.mkdir(parents=True, exist_ok=True)

    def events(self) -> list[dict]:
        if not self.log.exists():
            return []
        with self.log.open(encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]

    def _append(self, event: dict) -> dict:
        event = {"time_utc": datetime.now(UTC).isoformat(timespec="seconds")} | event
        with self.log.open("a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")
        return event

    def _check(self, reviewer: str, cell_id: str) -> None:
        if not REVIEWER.match(reviewer):
            raise ValueError("reviewer id: 1-32 letters, digits, '-' or '_'")
        if cell_id not in self.sample:
            raise ValueError(f"{cell_id} is not in the sample")

    def assessed(self, reviewer: str, cell_id: str) -> bool:
        return any(
            e["type"] == "assessment" and e["reviewer"] == reviewer and e["cell_id"] == cell_id
            for e in self.events()
        )

    def next_cell(self, reviewer: str) -> str | None:
        done = {
            e["cell_id"]
            for e in self.events()
            if e["type"] == "agreement" and e["reviewer"] == reviewer
        }
        return next((c for c in self.order if c not in done), None)

    def assess(
        self,
        reviewer: str,
        cell_id: str,
        geometry: str,
        transcription: str,
        illegible: bool,
        empty: bool,
    ) -> dict:
        self._check(reviewer, cell_id)
        if geometry not in GEOMETRY:
            raise ValueError(f"geometry must be one of {GEOMETRY}")
        if not (transcription.strip() or illegible or empty):
            raise ValueError("enter a transcription or mark the cell illegible or empty")
        self._append(
            {
                "type": "assessment",
                "reviewer": reviewer,
                "cell_id": cell_id,
                "geometry": geometry,
                "transcription": transcription.strip(),
                "illegible": illegible,
                "empty": empty,
            }
        )
        return {"registered_years": self.reveal(reviewer, cell_id)}

    def reveal(self, reviewer: str, cell_id: str) -> list[str]:
        self._check(reviewer, cell_id)
        if not self.assessed(reviewer, cell_id):
            raise PermissionError("record the assessment before the registered year is shown")
        return self.registered.get(cell_id, [])

    def agree(self, reviewer: str, cell_id: str, agreement: str, note: str = "") -> dict:
        self._check(reviewer, cell_id)
        if agreement not in AGREEMENT:
            raise ValueError(f"agreement must be one of {AGREEMENT}")
        if not self.assessed(reviewer, cell_id):
            raise PermissionError("record the assessment first")
        return self._append(
            {
                "type": "agreement",
                "reviewer": reviewer,
                "cell_id": cell_id,
                "agreement": agreement,
                "note": note,
            }
        )


def latest(events: list[dict], kind: str) -> dict[tuple[str, str], dict]:
    """The last event of a kind per (reviewer, cell); earlier ones stay in the log."""
    out = {}
    for e in events:
        if e["type"] == kind:
            out[(e["reviewer"], e["cell_id"])] = e
    return out


def report(sample: list[dict], events: list[dict]) -> dict:
    """Weighted estimates per reviewer; geometry and transcription kept apart."""
    assessments = latest(events, "assessment")
    agreements = latest(events, "agreement")
    reviewers = sorted({r for r, _ in assessments})
    out: dict = {"reviewers": reviewers, "assessments": len(assessments), "per_reviewer": {}}
    for rv in reviewers:
        geo = {c: a["geometry"] == "correct_row" for (r, c), a in assessments.items() if r == rv}
        agree = {
            c: a["agreement"] == "agree"
            for (r, c), a in agreements.items()
            if r == rv and a["agreement"] != "unsure"
        }
        out["per_reviewer"][rv] = {
            "geometry_correct_row": weighted_estimate(sample, geo),
            "register_year_agrees": weighted_estimate(sample, agree),
        }
    cells = defaultdict(dict)
    for (r, c), a in assessments.items():
        cells[c][r] = a["geometry"]
    multi = {c: v for c, v in cells.items() if len(v) > 1}
    out["cells_with_several_reviewers"] = len(multi)
    out["geometry_pairwise_agreement"] = (
        round(sum(len(set(v.values())) == 1 for v in multi.values()) / len(multi), 3)
        if multi
        else None
    )
    return out


PAGE = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>Blind crop review</title><style>
body{font:15px system-ui,sans-serif;max-width:900px;margin:2em auto;color:#222}
img{image-rendering:pixelated;border:1px solid #999}#crop{height:180px}#ctx{max-width:100%}
fieldset{margin:1em 0}label{margin-right:1em}#reveal{font-size:28px}button{font-size:15px}
</style></head><body><h1>Blind crop review</h1>
<p>Reviewer <b id="who"></b>. Judge the crop first; the register is shown only afterwards.</p>
<div id="item"></div><script>
const rv=new URLSearchParams(location.search).get('reviewer')||'';
document.getElementById('who').textContent=rv;
async function api(p,b){const r=await fetch(p,b?{method:'POST',body:JSON.stringify(b)}:{});
 const j=await r.json(); if(!r.ok) throw new Error(j.error); return j;}
async function load(){
 const it=await api('/api/next?reviewer='+encodeURIComponent(rv));
 const d=document.getElementById('item');
 if(!it.cell_id){d.innerHTML='<p>All sampled cells reviewed. Thank you.</p>';return;}
 d.innerHTML=`<p>Cell <code>${it.cell_id}</code> (${it.done} of ${it.total} done)</p>
 <img id="crop" src="/crop/${it.cell_id}.png" alt="birth-year crop"><p>Surrounding rows (birth-year
 column outlined):</p><img id="ctx" src="/context/${it.cell_id}.png" alt="context">
 <form id="f"><fieldset><legend>1. Geometry</legend>${['correct_row','cut_off','wrong_row','unsure']
 .map(g=>`<label><input type=radio name=g value=${g} required> ${g.replace('_',' ')}</label>`)
 .join('')}</fieldset>
 <fieldset><legend>2. Transcription</legend><input name=t autocomplete=off placeholder="e.g. 1847">
 <label><input type=checkbox name=i> illegible</label>
 <label><input type=checkbox name=e> empty</label></fieldset>
 <button>Save assessment and reveal register</button></form><div id="after"></div>`;
 document.getElementById('f').onsubmit=async ev=>{ev.preventDefault();const f=ev.target;
  try{const r=await api('/api/assess',{reviewer:rv,cell_id:it.cell_id,geometry:f.g.value,
   transcription:f.t.value,illegible:f.i.checked,empty:f.e.checked});
   f.querySelectorAll('input,button').forEach(x=>x.disabled=true);
   const ys=r.registered_years.length?r.registered_years.join(', '):'(no linked record)';
   document.getElementById('after').innerHTML=`<p>Registered: <span id=reveal></span></p>
   <p>3. Does the crop show the registered year?</p>${['agree','disagree','unsure'].map(a=>
   `<button data-a=${a}>${a}</button> `).join('')} <input id=note placeholder="note (optional)">`;
   document.getElementById('reveal').textContent=ys;
   document.querySelectorAll('[data-a]').forEach(b=>b.onclick=async()=>{await api('/api/agree',
   {reviewer:rv,cell_id:it.cell_id,agreement:b.dataset.a,
    note:document.getElementById('note').value});load();});
  }catch(e){alert(e.message);}};}
if(!rv){document.getElementById('item').textContent='Open this page as /?reviewer=<pseudonym>.';}
else load();
</script></body></html>"""


def serve(store: ReviewStore, cfg: dict, root: Path, run: Path, port: int) -> None:
    doc = cfg["document"]
    pages = {p["folio"]: p for p in json.loads((run / "pages.json").read_text(encoding="utf-8"))}
    jpegs = lt.extract_pages(root / doc["pdf"])

    @functools.lru_cache(maxsize=3)
    def page_image(folio: int) -> np.ndarray:
        return lt.decode(jpegs[folio + doc["first_folio_pdf_page"] - 2])

    def context(cell_id: str) -> bytes:
        folio, row = int(cell_id.split("-f")[1][:3]), int(cell_id.split("-r")[1][:2])
        img = page_image(folio).copy()
        grid = pages[folio]["grid"]
        rows = [lt.Line(a, b, m) for a, b, m in grid["rows"]]
        cols = [lt.Line(a, b, m, r) for a, b, m, r in grid["columns"]]
        g = lt.Grid(cols, rows, row_spacing=float(pages[folio]["row_pitch"]))
        quad = lt.cell_quad(g, row, *lt.BIRTH_YEAR_COLUMN).astype(np.int32)
        cv2.polylines(img, [quad], True, (0, 140, 255), 2)
        y0 = int(rows[max(0, row - 2)].at(0)) - 5
        y1 = int(rows[min(lt.ROWS, row + 1)].at(0)) + 25
        x1 = int(cols[7].at(y0)) + 200
        return cv2.imencode(".png", img[max(0, y0) : y1, :x1])[1].tobytes()

    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, body: bytes, kind: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, obj: dict) -> None:
            self._send(code, json.dumps(obj).encode(), "application/json")

        def do_GET(self) -> None:
            path, _, query = self.path.partition("?")
            try:
                if path == "/":
                    self._send(200, PAGE.encode(), "text/html; charset=utf-8")
                elif path == "/api/next":
                    reviewer = query.removeprefix("reviewer=")
                    if not REVIEWER.match(reviewer):
                        raise ValueError("reviewer id: 1-32 letters, digits, '-' or '_'")
                    cell = store.next_cell(reviewer)
                    done = store.order.index(cell) if cell else len(store.order)
                    self._json(200, {"cell_id": cell, "done": done, "total": len(store.order)})
                elif m := re.fullmatch(r"/(crop|context)/([\w-]+)\.png", path):
                    kind, cell_id = m.groups()
                    if cell_id not in store.sample:
                        raise ValueError("not in the sample")
                    if kind == "crop":
                        body = (run / "crops" / "original" / f"{cell_id}.png").read_bytes()
                    else:
                        body = context(cell_id)
                    self._send(200, body, "image/png")
                else:
                    self._json(404, {"error": "not found"})
            except (ValueError, PermissionError) as e:
                self._json(400, {"error": str(e)})

        def do_POST(self) -> None:
            try:
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.path == "/api/assess":
                    res = store.assess(
                        body["reviewer"],
                        body["cell_id"],
                        body["geometry"],
                        str(body.get("transcription", "")),
                        bool(body.get("illegible")),
                        bool(body.get("empty")),
                    )
                elif self.path == "/api/agree":
                    res = store.agree(
                        body["reviewer"], body["cell_id"], body["agreement"], body.get("note", "")
                    )
                else:
                    self._json(404, {"error": "not found"})
                    return
                self._json(200, res)
            except (ValueError, PermissionError, KeyError) as e:
                self._json(400, {"error": str(e)})

        def log_message(self, *args: object) -> None:  # keep cell ids out of the console
            pass

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"review page: http://127.0.0.1:{port}/?reviewer=<pseudonym>  (Ctrl+C stops)")
    server.serve_forever()


def _registered(run: Path) -> dict[str, list[str]]:
    path = run / "alignment.csv"
    out: dict[str, list[str]] = defaultdict(list)
    if path.exists():
        with path.open(encoding="utf-8") as f:
            for a in csv.DictReader(f):
                if a["cell_id"]:
                    out[a["cell_id"]].append(a["reference_value"])
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Sprint 1.5 blind crop review (local only).")
    ap.add_argument("command", choices=["sample", "serve", "report"])
    ap.add_argument("--config", type=Path, default=Path("configs/ledger_07393_v3.toml"))
    ap.add_argument("--root", type=Path, default=Path())
    ap.add_argument("--size", type=int, default=100)
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args(argv)
    cfg = lp.load_config(a.config)
    run = a.root / cfg["out"]["dir"]
    review = run / "review"
    sample_path = review / "sample.csv"
    if a.command == "sample":
        with (run / "cells.csv").open(encoding="utf-8") as f:
            cells = list(csv.DictReader(f))
        rows = stratified_sample(cells, a.size)
        review.mkdir(parents=True, exist_ok=True)
        lp.write_csv(sample_path, rows)
        counts = defaultdict(lambda: [0, 0])
        for r in rows:
            counts[r["stratum"]] = [r["stratum_sample"], r["stratum_size"]]
        print(json.dumps({s: f"{n} of {big}" for s, (n, big) in counts.items()}, indent=1))
        return 0
    with sample_path.open(encoding="utf-8") as f:
        sample = list(csv.DictReader(f))
    store = ReviewStore(review / "reviews.jsonl", sample, _registered(run))
    if a.command == "serve":
        serve(store, cfg, a.root, run, a.port)
    else:
        print(json.dumps(report(sample, store.events()), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
