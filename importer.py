"""Reads job lists dropped into the inbox folder (JSON or CSV) and turns them into Jobs.
Processed files are moved to inbox/done/ once the daily workbook has been written."""
from __future__ import annotations

import csv
import hashlib
import json
import logging
import re
from pathlib import Path

from models import Job
from sources import _dmy, _iso_date, _num, _remote, _text

log = logging.getLogger("furas")

CSV_COLUMNS = {"title": ("title", "job title"), "employer": ("employer", "company"), "location": ("location",),
               "salary": ("salary",), "closes": ("closing date", "closes", "deadline"),
               "apply_url": ("link", "url", "apply_url"), "description": ("description",)}


def _id(title: str, employer: str, location: str) -> str:
    return hashlib.sha1(f"{title}|{employer}|{location}".lower().encode()).hexdigest()[:12]


def _str(v) -> str:
    return str(v).strip() if v is not None else ""


def _job(source: str, title, employer=None, location=None, source_id=None, **extra) -> Job:
    title, employer, location = _text(title), _str(employer), _str(location)
    return Job(source=source, source_id=_str(source_id) or _id(title, employer, location),
               title=title, employer=employer, location=location, **extra)


def parse_salary(text) -> tuple[float | None, float | None]:
    """'£30,000 - £34,000' -> (30000, 34000); '£30k' -> (30000, 30000)."""
    nums = []
    for n, k in re.findall(r"(\d[\d,]*(?:\.\d+)?)\s*(k?)", str(text or "").lower()):
        v = float(n.replace(",", ""))
        nums.append(v * 1000 if k else v)
    nums = [v for v in nums if v > 0]
    return (min(nums), max(nums)) if nums else (None, None)


def parse_json_file(path: Path) -> list[Job]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
        raise ValueError('expected an object with a "jobs" list')
    source = _str(data.get("source")) or "Import"
    jobs = []
    for it in data["jobs"]:
        if not isinstance(it, dict) or not _text(it.get("title")):
            continue
        rem = _str(it.get("remote")).lower()
        jobs.append(_job(source, it.get("title"), it.get("employer"), it.get("location"), it.get("source_id"),
                         salary_min=_num(it.get("salary_min")), salary_max=_num(it.get("salary_max")),
                         posted=_iso_date(it.get("posted")), closes=_iso_date(it.get("closes")),
                         description=_text(it.get("description")), apply_url=_str(it.get("apply_url")),
                         contract_type=_str(it.get("contract_type")).lower(),
                         remote=rem if rem in ("remote", "hybrid") else _remote(rem)))
    return jobs


def parse_csv_file(path: Path) -> list[Job]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows or not any(k for k in rows[0]):
        return []
    lower = {(k or "").strip().lower(): k for k in rows[0]}
    cols = {field: next((lower[n] for n in names if n in lower), None) for field, names in CSV_COLUMNS.items()}
    if not cols["title"]:
        raise ValueError("no title column")
    get = lambda row, field: _str(row.get(cols[field])) if cols[field] else ""
    jobs = []
    for row in rows:
        if not get(row, "title"):
            continue
        lo, hi = parse_salary(get(row, "salary"))
        closes = get(row, "closes")
        jobs.append(_job(f"Import ({path.name})", get(row, "title"), get(row, "employer"), get(row, "location"),
                         salary_min=lo, salary_max=hi, closes=_iso_date(closes) or _dmy(closes),
                         description=_text(get(row, "description")), apply_url=get(row, "apply_url")))
    return jobs


def read_inbox(folder: Path) -> tuple[list[Job], list[Path]]:
    """Every job from the *.json / *.csv files directly in folder, plus the files that were read cleanly."""
    folder = Path(folder)
    if not folder.is_dir():
        return [], []
    jobs: list[Job] = []
    files: list[Path] = []
    for path in sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in (".json", ".csv")):
        try:
            found = parse_json_file(path) if path.suffix.lower() == ".json" else parse_csv_file(path)
        except Exception as e:
            log.warning("Inbox: skipped %s (%s), left in place", path.name, e)
            continue
        jobs += found
        files.append(path)
    if files:
        log.info("Inbox: %d jobs from %d file(s)", len(jobs), len(files))
    return jobs, files


def archive(files: list[Path], folder: Path) -> None:
    """Move processed files into folder/done/, adding -1, -2 ... rather than overwriting."""
    done = Path(folder) / "done"
    done.mkdir(parents=True, exist_ok=True)
    for path in files:
        target, n = done / path.name, 0
        while target.exists():
            n += 1
            target = done / f"{path.stem}-{n}{path.suffix}"
        try:
            path.rename(target)
        except OSError as e:
            log.warning("Inbox: could not move %s to done/ (%s)", path.name, e)
