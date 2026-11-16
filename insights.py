"""Daily snapshot of every tech / graduate job, summarised into market insights (skills, certs, pay, employers).
Lives in the same SQLite file as store.Store, in its own table job_snapshots."""
from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path
from statistics import median

from models import Job, job_key
from score import _mid

SCHEMA = """CREATE TABLE IF NOT EXISTS job_snapshots (day TEXT, key TEXT, title TEXT, employer TEXT, role_group TEXT,
    is_tech INT, is_graduate INT, in_gm INT, salary REAL, certs TEXT, skills TEXT, clearance TEXT, years INT,
    PRIMARY KEY(day, key))"""


def _connect(db_path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(str(db_path))
    db.execute(SCHEMA)
    return db


def _day(d: date | str) -> date:
    return d if isinstance(d, date) else date.fromisoformat(d)


def _skill_pattern(skill: str) -> re.Pattern:
    """Whole word / phrase, case-insensitive: 'python' not in 'pythonic', 'sql' not in 'nosql'.
    Lookarounds (not \\b) so skills ending in symbols like 'mitre att&ck' or 'c++' still work; any run of
    whitespace between words matches."""
    body = r"\s+".join(re.escape(w) for w in skill.split())
    return re.compile(rf"(?<![a-z0-9]){body}(?![a-z0-9])", re.I)


def match_skills(text: str, skills: list[str]) -> list[str]:
    return [s for s in skills if _skill_pattern(s).search(text or "")]


def snapshot(db_path: Path, jobs: list[Job], today: date | str, skills: list[str]) -> int:
    """Write today's row for every tech / graduate job (re-running the same day replaces, never doubles)."""
    day, skills = _day(today).isoformat(), [s.lower() for s in skills or []]
    rows = []
    for j in jobs:
        if not (j.is_tech or j.is_graduate):
            continue
        req = j.requirements or {}
        salary = None if j.is_contract else _mid(j)
        rows.append((day, j.key or job_key(j), j.title, j.employer, j.role_group, int(j.is_tech), int(j.is_graduate),
                     int(j.in_gm), salary, json.dumps(req.get("certs") or []),
                     json.dumps(match_skills(f"{j.title} {j.description}", skills)), req.get("clearance") or "",
                     req.get("years")))
    db = _connect(db_path)
    db.executemany("INSERT OR REPLACE INTO job_snapshots VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    db.commit()
    db.close()
    return len(rows)


def _round500(v: float) -> int:
    return int(v / 500 + 0.5) * 500


def _latest(db: sqlite3.Connection, start: str, end: str) -> list[sqlite3.Row]:
    """One row per job key: its most recent snapshot between start and end (inclusive)."""
    return db.execute("""SELECT s.* FROM job_snapshots s JOIN (SELECT key, MAX(day) d FROM job_snapshots
        WHERE day BETWEEN ? AND ? GROUP BY key) m ON s.key = m.key AND s.day = m.d""", (start, end)).fetchall()


def _top(counter: Counter, total: int, n: int) -> list[tuple[str, int, float]]:
    ranked = sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))[:n]
    return [(k, c, round(100 * c / total, 1)) for k, c in ranked]


def summarise(db_path: Path, today: date | str, days: int = 30) -> dict:
    t = _day(today)
    iso = lambda d: d.isoformat()
    db = _connect(db_path)
    db.row_factory = sqlite3.Row
    start, end = iso(t - timedelta(days=days - 1)), iso(t)
    rows = _latest(db, start, end)
    total = len(rows)

    skills, certs = Counter(), Counter()
    pay_all, pay_gm, grad = defaultdict(list), defaultdict(list), []
    for r in rows:
        skills.update(set(json.loads(r["skills"] or "[]")))
        certs.update(set(json.loads(r["certs"] or "[]")))
        if r["salary"]:
            g = r["role_group"] or "other"
            pay_all[g].append(r["salary"])
            if r["in_gm"]:
                pay_gm[g].append(r["salary"])
            if r["is_graduate"]:
                grad.append(r["salary"])

    med = lambda v: _round500(median(v)) if len(v) >= 3 else None
    groups = sorted(((g, med(v), len(v), med(pay_gm[g]), len(pay_gm[g])) for g, v in pay_all.items() if len(v) >= 3),
                    key=lambda x: (-x[2], x[0]))

    # employers: distinct jobs in the last 7 days vs the 7 before that
    def by_employer(a: date, b: date) -> Counter:
        return Counter(r["employer"] for r in _latest(db, iso(a), iso(b)) if r["employer"])
    last = by_employer(t - timedelta(days=6), t)
    prev = by_employer(t - timedelta(days=13), t - timedelta(days=7))
    employers = [(e, c, prev.get(e, 0)) for e, c in sorted(last.items(), key=lambda kv: (-kv[1], kv[0]))[:10]]

    volume = [tuple(r) for r in db.execute("""SELECT day, SUM(is_tech), SUM(is_graduate) FROM job_snapshots
        WHERE day BETWEEN ? AND ? GROUP BY day ORDER BY day""", (start, end))]
    days_covered = len(volume)
    db.close()
    return {
        "days_covered": days_covered,
        "jobs": total,
        "skills": _top(skills, total, 15),
        "certs": _top(certs, total, 10),
        "salary_by_group": groups,
        "graduate_salary": (_round500(median(grad)), len(grad)) if grad else (None, 0),
        "employers": employers,
        "volume": volume,
    }
