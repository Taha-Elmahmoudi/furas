"""
Hand-labelled jobs: a ground truth for the scoring.
  python labels.py export [--n 80]   pick jobs across every band -> labels/labels.csv (fill the 'label' column)
  python labels.py check             how often Strong is right, and the worst misses, against the current workbook
Labels are apply / maybe / no. The CSV is kept, so re-run check after every scoring change.
"""
from __future__ import annotations

import argparse
import csv
import random
import sys
from pathlib import Path

from openpyxl import load_workbook

from models import Job, job_key

ROOT = Path(__file__).resolve().parent
LABELS_CSV = ROOT / "labels" / "labels.csv"
SHEET = "All open jobs"
BANDS = ["Strong", "Good", "Stretch", "Low"]
SPREAD = {"Strong": 0.30, "Good": 0.30, "Stretch": 0.25, "Low": 0.15}   # share of an export per band
LABELS = ("apply", "maybe", "no")
COLS = ["key", "title", "employer", "location", "band", "score", "link", "label", "note"]


def key_of(d: dict) -> str:
    """Same key as the store: employer | title | town, so a job keeps its label across runs."""
    return job_key(Job(source="sheet", source_id="", title=d.get("title") or "", employer=d.get("employer") or "",
                       location=d.get("location") or ""))


def read_jobs(path: Path, sheet: str = SHEET) -> list[dict]:
    """Rows of the workbook's jobs tab as dicts: key, title, employer, location, band, score, link."""
    ws = load_workbook(path)[sheet]
    header = next(r for r in ws.iter_rows(min_row=1, max_row=5) if r[0].value == "Score")
    col = {c.value: c.column for c in header if c.value}
    rows = []
    for r in range(header[0].row + 1, ws.max_row + 1):
        title = ws.cell(r, col["Job title"]).value
        if not title:
            continue
        apply = ws.cell(r, col["Apply"]).hyperlink
        other = str(ws.cell(r, col["Other links"]).value or "").split()
        d = {"title": title, "employer": ws.cell(r, col["Employer"]).value or "",
             "location": ws.cell(r, col["Location"]).value or "", "band": ws.cell(r, col["Fit"]).value or "",
             "score": ws.cell(r, col["Score"]).value, "link": apply.target if apply else (other[0] if other else "")}
        d["key"] = key_of(d)
        rows.append(d)
    return rows


def pick_for_labelling(rows: list[dict], n: int, already: set[str], seed: int = 0) -> list[dict]:
    """n jobs not in `already`, spread across bands by SPREAD; bands short of jobs give their share to the others."""
    rng = random.Random(seed)
    pools = {b: [r for r in rows if r.get("band") == b and r.get("key") not in already] for b in BANDS}
    for p in pools.values():
        rng.shuffle(p)
    picked = []
    for b in BANDS:
        want = round(n * SPREAD[b])
        picked += pools[b][:want]
        del pools[b][:want]
    for b in BANDS:
        while len(picked) < n and pools[b]:
            picked.append(pools[b].pop())
    return picked[:n]


def evaluate(rows: list[dict], labels: list[dict]) -> dict:
    """Labelled rows against the current rows. A labelled job no longer in `rows` keeps its saved band ('stale')."""
    by_key = {r["key"]: r for r in rows}
    counts = {b: {l: 0 for l in LABELS} for b in BANDS}
    misses, stale, skipped = [], 0, 0
    for lab in labels:
        label = (lab.get("label") or "").strip().lower()
        if label not in LABELS:
            skipped += bool(label)
            continue
        cur = by_key.get(lab.get("key") or "") or by_key.get(key_of(lab))
        if cur is None:
            stale += 1
            cur = lab
        band, score = cur.get("band") or "", cur.get("score")
        if band not in counts:
            continue
        counts[band][label] += 1
        why = "apply but scored low" if (label == "apply" and band in ("Stretch", "Low")) else \
              "no but scored Strong" if (label == "no" and band == "Strong") else ""
        if why:
            misses.append({"title": cur.get("title", ""), "employer": cur.get("employer", ""), "band": band,
                           "score": score, "label": label, "why": why, "note": lab.get("note", "")})
    strong = sum(counts["Strong"].values())
    applies = sum(counts[b]["apply"] for b in BANDS)
    misses.sort(key=lambda m: (m["label"], _num(m["score"]) if m["label"] == "apply" else -_num(m["score"])))
    return {"counts": counts, "n": sum(sum(c.values()) for c in counts.values()), "stale": stale, "skipped": skipped,
            "precision_strong": counts["Strong"]["apply"] / strong if strong else None,
            "recall": (counts["Strong"]["apply"] + counts["Good"]["apply"]) / applies if applies else None,
            "misses": misses}


def _num(x) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def report(res: dict) -> str:
    pct = lambda v: "n/a" if v is None else f"{v:.0%}"
    out = [f"Labelled jobs: {res['n']}" + (f" ({res['stale']} no longer in the workbook, saved band used)" if res["stale"] else "")
           + (f", {res['skipped']} with an unknown label skipped" if res["skipped"] else ""), "",
           f"{'Band':8} {'apply':>6} {'maybe':>6} {'no':>6}"]
    out += [f"{b:8} {c['apply']:6} {c['maybe']:6} {c['no']:6}" for b, c in res["counts"].items()]
    out += ["", f"Precision of Strong (apply / all Strong): {pct(res['precision_strong'])}",
            f"Recall (apply in Strong or Good / all apply): {pct(res['recall'])}"]
    if res["misses"]:
        out += ["", "Worst misses (tune score.py with these):"]
        out += [f"  {m['score']!s:>4} {m['band']:8} {m['why']:22} {m['title']} - {m['employer']}"
                + (f"  ({m['note']})" if m.get("note") else "") for m in res["misses"]]
    return "\n".join(out)


def read_labels(path: Path) -> list[dict]:
    if not Path(path).exists():
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def append_labels(path: Path, picked: list[dict]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists() or path.stat().st_size == 0
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS, extrasaction="ignore")
        if new:
            w.writeheader()
        for d in picked:
            w.writerow({**{c: "" for c in COLS}, **d})


def latest_workbook() -> Path:
    books = sorted((ROOT / "output").glob("Furas Jobs*.xlsx"), key=lambda p: p.stat().st_mtime)
    return books[-1] if books else ROOT / "output" / "Furas Jobs.xlsx"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Hand labels for the Furas scoring")
    ap.add_argument("command", choices=["export", "check"])
    ap.add_argument("--n", type=int, default=80, help="jobs to add to the label sheet (export)")
    ap.add_argument("--workbook", type=Path, help="default: newest output/Furas Jobs*.xlsx")
    ap.add_argument("--labels", type=Path, default=LABELS_CSV, help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    book = args.workbook or latest_workbook()
    if not book.exists():
        print(f"No workbook at {book}: run furas.py first")
        return 1
    rows, labels = read_jobs(book), read_labels(args.labels)
    if args.command == "export":
        picked = pick_for_labelling(rows, args.n, {l.get("key") or key_of(l) for l in labels})
        append_labels(args.labels, picked)
        bands = {b: sum(p["band"] == b for p in picked) for b in BANDS}
        print(f"Added {len(picked)} jobs to {args.labels} " + ", ".join(f"{v} {b}" for b, v in bands.items() if v))
        print("Open it, read each job and type apply, maybe or no in the 'label' column (note is optional). "
              "Then: python labels.py check")
    else:
        print(f"Workbook: {book.name}")
        print(report(evaluate(rows, labels)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
