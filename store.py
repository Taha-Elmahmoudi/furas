"""Remembers every job between runs (first seen date) and merges copies of the same job."""
from __future__ import annotations

import sqlite3
from datetime import date
from pathlib import Path

from models import Job, job_key


def dedupe(jobs: list[Job]) -> list[Job]:
    """One record per job (employer + title + town); keeps the fullest details and every link.
    Copies across sites (Reed + Adzuna + Indeed) merge. Two postings from the SAME source with DIFFERENT ids are
    different jobs sharing a title (e.g. a Technology and a Cyber "Graduate Programme" on one Workday site), so the
    second gets a "#2" on the title part of its key and stays its own row with its own apply link."""
    merged: dict[str, Job] = {}
    ids: dict[str, set[tuple[str, str]]] = {}   # key -> (source, source_id) of every copy merged into it
    for j in jobs:
        j.key = base = j.key or job_key(j)
        for n in range(2, 50):                   # move along to key#2, #3... while the slot holds a sibling posting
            cur = merged.get(j.key)
            if not cur or not _sibling(ids[j.key], j) or _same_advert(cur, j):
                break
            head, town = base.rsplit("|", 1)
            j.key = f"{head}#{n}|{town}"
        ids.setdefault(j.key, set()).add((j.source, j.source_id))
        if not cur:
            merged[j.key] = j
            continue
        _merge(cur, j)
    return _collapse_towns(_merge_uk_wide(list(merged.values())))


UK_WIDE = {"", "uk", "united kingdom", "great britain", "england", "remote", "uk remote", "remote uk"}


def _merge(cur: Job, j: Job) -> None:
    """Fold copy j into record cur: fill gaps, keep the longest description and every link."""
    for f in ("salary_min", "salary_max", "lat", "lon", "posted", "closes", "contract_type", "contract_time",
          "remote", "category"):
        if not getattr(cur, f) and getattr(j, f):
            setattr(cur, f, getattr(j, f))
    if len(j.description or "") > len(cur.description or ""):
        cur.description = j.description
    links = [j.apply_url, *j.other_links]
    if j.source == "Career page" and j.apply_url and "Career page" not in cur.source:
        links, cur.apply_url = [cur.apply_url, *j.other_links], j.apply_url   # the employer's own link wins
    for link in links:
        if link and link != cur.apply_url and link not in cur.other_links:
            cur.other_links.append(link)
    if cur.source != j.source and j.source not in cur.source:
        cur.source = f"{cur.source} + {j.source}"
    cur.snippet_only = cur.snippet_only and j.snippet_only      # one full-text copy is enough


def _merge_uk_wide(jobs: list[Job]) -> list[Job]:
    """A copy listed as just "UK" (no town) merges into the same employer + title in one real town, when it is
    from another site or has the same wording: job boards often repost a town job as UK-wide."""
    by_head: dict[str, list[Job]] = {}
    for j in jobs:
        by_head.setdefault(j.key.rsplit("|", 1)[0], []).append(j)
    drop = set()
    for group in by_head.values():
        towns = [j for j in group if (j.location or "").split(",")[0].strip().lower() not in UK_WIDE]
        if len(towns) != 1:
            continue
        for j in group:
            if j is not towns[0] and (j.source != towns[0].source or _same_advert(towns[0], j)):
                _merge(towns[0], j)
                drop.add(id(j))
    return [j for j in jobs if id(j) not in drop]


def _sibling(seen: set[tuple[str, str]], j: Job) -> bool:
    """True when the merged record already holds a posting from j's source under a different id."""
    return bool(j.source_id) and any(s == j.source and sid != j.source_id for s, sid in seen)


def _same_advert(a: Job, b: Job) -> bool:
    """Same wording = the same advert posted twice (CrowdStrike lists one role under several ids), so merge.
    Different wording under one title (Technology vs Cyber graduate stream) stays apart."""
    norm = lambda s: " ".join((s or "").lower().replace("\u2019", "'").split())[:600]
    return bool(a.description and b.description) and norm(a.description) == norm(b.description)


def _collapse_towns(jobs: list[Job], min_towns: int = 3) -> list[Job]:
    """The same advert posted in 3+ towns by one employer (common for agencies and training firms)
    becomes one row: the first town by key, plus a count of the other places."""
    groups: dict[str, list[Job]] = {}
    for j in jobs:
        groups.setdefault(j.key.rsplit("|", 1)[0], []).append(j)
    out = []
    for g in groups.values():
        if len(g) < min_towns:
            out += g
            continue
        keep = min(g, key=lambda j: j.key)
        keep.location = f"{keep.location}, +{len(g) - 1} other places"
        out.append(keep)
    return out


class Store:
    def __init__(self, path: Path):
        self.db = sqlite3.connect(str(path))
        self.db.execute("CREATE TABLE IF NOT EXISTS jobs (key TEXT PRIMARY KEY, first_seen TEXT, last_seen TEXT)")

    def upsert(self, jobs: list[Job], today: date) -> None:
        for j in jobs:
            j.key = j.key or job_key(j)
            row = self.db.execute("SELECT first_seen FROM jobs WHERE key=?", (j.key,)).fetchone()
            if row:
                j.first_seen, j.new = date.fromisoformat(row[0]), False
                self.db.execute("UPDATE jobs SET last_seen=? WHERE key=?", (today.isoformat(), j.key))
            else:
                j.first_seen, j.new = today, True
                self.db.execute("INSERT INTO jobs VALUES (?,?,?)", (j.key, today.isoformat(), today.isoformat()))
        self.db.commit()
