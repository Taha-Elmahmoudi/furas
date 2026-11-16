"""Fit score 0-100 with plain-English reasons. Nothing is filtered out: a poor fit just scores
lower and says why. Weights are simple on purpose — tune them after the first runs."""
from __future__ import annotations

from collections import defaultdict
from datetime import date

from enrich import _has
from models import Job

BANDS = [(60, "Strong"), (45, "Good"), (30, "Stretch"), (0, "Low")]   # tuned on the first real run (2026-11-09)


def _mid(j: Job) -> float | None:
    vals = [v for v in (j.salary_min, j.salary_max) if v]
    if not vals:
        return None
    m = sum(vals) / len(vals)
    return m * 37.5 * 52 if m < 200 else m     # hourly / daily rates -> rough yearly figure


def _top_quartile(values: list[float]) -> float | None:
    if len(values) < 4:
        return None
    s = sorted(values)
    return s[int(len(s) * 0.75)]


def score_jobs(jobs: list[Job], profile: dict, today: date) -> None:
    main = set(profile.get("main_groups") or [])
    skills = [s.lower() for s in profile.get("skills") or []]
    entry = [w.lower() for w in profile.get("entry_words") or []]
    senior = [w.lower() for w in profile.get("senior_words") or []]

    by_group, all_tech = defaultdict(list), []
    for j in jobs:
        m = None if j.is_contract else _mid(j)
        if m:
            by_group[j.role_group or ("everyday" if j.is_everyday else "other")].append(m)
            if j.is_tech:
                all_tech.append(m)
    cut = {g: _top_quartile(v) for g, v in by_group.items()}
    tech_cut = _top_quartile(all_tech)

    for j in jobs:
        s, why, miss = 0, [], []
        title, desc = j.title.lower(), (j.description or "").lower()
        # what kind of role
        if j.role_group in main:
            s += 40; why.append(f"target role: {j.role_group}")
        elif j.role_group == "Cyber (general)":
            s += 30; why.append("cyber / security role")
        elif j.is_tech:
            s += 22; why.append("tech role")
        elif j.is_everyday:
            s += 25
        else:
            s += 5; miss.append("not one of your target roles")
        hits = [k for k in skills if k in desc]
        if hits:
            s += min(15, 3 * len(hits)); why.append("your skills: " + ", ".join(hits[:5]))
        # level — disqualifiers don't subtract, they CAP the score (see caps below); nothing is filtered out
        caps = []                                   # (max score, reason)
        if j.is_graduate or any(_has(title, w) for w in entry):
            s += 10; why.append("graduate / entry level")
        elif any(_has(title, w) for w in senior):
            caps.append((29, "senior role"))
        # pay
        m = None if j.is_contract else _mid(j)
        if j.is_contract:
            miss.append("contract role: pay may be a day / hourly rate, not a salary")
        if j.is_training_ad:
            s -= 25; miss.append("looks like a paid training course, not a job: check before applying")
        c = cut.get(j.role_group or ("everyday" if j.is_everyday else "other")) or (tech_cut if j.is_tech else None)
        j.high_pay = bool(m and c and m >= c)
        if j.high_pay:
            s += 10; why.append(f"high pay for this kind of role ({j.salary_text})")
        # where
        high_value = j.is_tech or j.high_pay or j.is_graduate
        if high_value:
            if j.in_gm:
                s += 15; why.append("Greater Manchester")
            elif j.remote == "remote":
                s += 12; why.append("remote")
            elif j.remote == "hybrid":
                s += 4; why.append("hybrid")
        else:
            d = j.distance_km
            if d is not None:
                s += 25 if d <= 5 else 18 if d <= 15 else 10 if d <= 30 else 4 if d <= 50 else 0
                if d > 50:
                    miss.append(f"far from home ({d:.0f} km)")
                elif d <= 15:
                    why.append(f"close to home ({d:.0f} km)")
        # freshness and employer
        if j.posted and (today - j.posted).days <= 2:
            s += 8; why.append("posted in the last 2 days")
        if j.well_known:
            s += 5; why.append("well-known employer")
        elif j.employer_size in ("full", "group"):
            s += 5; why.append("established employer (full accounts)")
        if j.is_agency:
            s -= 3; miss.append("advertised by a recruitment agency")
        # hard requirements: "can get it" notes nudge the score; real disqualifiers cap it
        r = j.requirements or {}
        if r.get("clearance_held"):                 # must ALREADY hold clearance (not "eligible to obtain")
            caps.append((29, f"must already hold {r.get('clearance') or 'SC/DV'} clearance"))
        elif r.get("clearance") == "DV":
            s -= 5; miss.append("DV clearance (usually needs ~10 years UK residency)")
        elif r.get("clearance") == "SC":
            s -= 2; miss.append("SC clearance (usually needs ~5 years UK residency)")
        if r.get("years") and r["years"] >= 3:      # 3-4 years: Stretch at most; 5+: Low
            caps.append((29 if r["years"] >= 5 else 44, f"asks for {r['years']}+ years' experience"))
        if j.snippet_only:                          # Adzuna-only: experience / clearance asked may be further down
            caps.append((59, "full advert not read (the job board only shows the start): check experience asked"))
        if r.get("students_only"):
            caps.append((29, "for current students only (you've graduated)"))
        if r.get("uk_nationality"):                 # probably fine, residency length unknown: no cap, just flag it
            miss.append("UK nationality / residency requirement: check")
        if r.get("right_to_work") == "no sponsorship":
            miss.append("no visa sponsorship")
        if j.closes and 0 <= (j.closes - today).days <= 7:
            why.append(f"closes in {(j.closes - today).days} days")

        j.score = max(0, min(100, s))
        if caps:                                    # capped jobs still appear, just lower
            j.score = min(j.score, min(c for c, _ in caps))
            miss += [reason for _, reason in caps]
        j.band = next(b for lim, b in BANDS if j.score >= lim)
        j.reasons, j.misfit = why, miss
        j.relocate = bool(high_value and not j.in_gm and j.remote != "remote"
                          and (j.high_pay or j.well_known or j.is_graduate))
