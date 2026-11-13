"""Alerts only for standouts: strong new jobs posted today, and graduate deadlines within 7 days."""
from __future__ import annotations

import subprocess
from datetime import date

from models import Job


def pick_alerts(jobs: list[Job], today: date, limit: int = 5) -> list[Job]:
    deadlines = [j for j in jobs if j.is_graduate and j.closes and 0 <= (j.closes - today).days <= 7
                 and j.band in ("Strong", "Good")]
    fresh = [j for j in jobs if j.band == "Strong" and j.new and j.posted and (today - j.posted).days <= 1]
    seen, out = set(), []
    for j in sorted(deadlines, key=lambda j: j.closes) + sorted(fresh, key=lambda j: -j.score):
        if id(j) not in seen:
            seen.add(id(j))
            out.append(j)
    return out[:limit]


def notify(jobs: list[Job], today: date) -> None:
    """macOS notifications (one per job)."""
    for j in jobs:
        if j.closes and j.is_graduate and (j.closes - today).days <= 7:
            head = f"Closes in {(j.closes - today).days} days"
        else:
            head = f"New {j.band.lower()} match ({j.score})"
        msg = f"{j.title} at {j.employer or 'unknown employer'}, {j.location}".replace('"', "'")
        subprocess.run(["osascript", "-e", f'display notification "{msg}" with title "Furas" subtitle "{head}"'],
                       check=False, capture_output=True)
