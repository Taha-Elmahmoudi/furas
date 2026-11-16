#!/usr/bin/env python3
"""
Furas — UK job hunting engine
  python furas.py                          daily run: the profile's searches -> output/Furas Jobs.xlsx
  python furas.py --role "data analyst"    search any role now -> output/Search - data analyst - <date>.xlsx
  python furas.py --role receptionist      everyday roles are searched near home and ranked by distance + pay
  python furas.py --profile profiles/sam.yaml   someone else's job hunt
Easiest: double-click Run_Furas.command.
"""
from __future__ import annotations

import argparse
import logging
import os
import re
import sys
from datetime import date, datetime
from pathlib import Path

from alerts import notify, pick_alerts
from enrich import classify, enrich
from importer import archive, read_inbox
from insights import snapshot, summarise
from itjobswatch import itjobswatch_data
from market import market_data
from models import Job, load_config, load_profile
from net import Net
from score import score_jobs
from sheet import read_applications, write_workbook
from sources import API_CALLS, adzuna_search, career_pages, nhs_search, reed_details, reed_search, warn
from store import Store, dedupe

ROOT = Path(__file__).resolve().parent
log = logging.getLogger("furas")


def _matches(job: Job, role: str) -> bool:
    words = [w for w in re.findall(r"[a-z0-9+]+", role.lower()) if len(w) > 2]
    return all(w in job.title.lower() for w in words)


def search_plan(profile: dict, args) -> list[tuple[str, str]]:
    """The (term, town) pairs to search. Daily runs search each term UK-wide, then again near
    the profile's local_search_where (if set), so local jobs aren't crowded out of the UK top 100."""
    if args.role:
        probe = Job(source="", source_id="", title=args.role)
        classify(probe, profile)
        return [(args.role, args.where or (profile.get("home", {}).get("town", "") if probe.is_everyday else ""))]
    local = "" if args.where else (profile.get("local_search_where") or "").strip()
    plan = []
    for q in profile.get("daily_searches") or []:
        plan.append((q, args.where or ""))
        if local:
            plan.append((q, local))
    return plan


def reed_detail_order(jobs: list[Job], profile: dict) -> list[Job]:
    """Reed jobs in the order their full adverts are fetched: target roles, then other tech, graduate, the rest."""
    for j in jobs:
        classify(j, profile)
    return sorted(jobs, key=lambda j: 0 if j.role_group else 1 if j.is_tech else 2 if j.is_graduate else 3)


def drop_off_target_nhs(jobs: list[Job], profile: dict) -> tuple[list[Job], int]:
    """NHS Jobs matches words anywhere in an advert, so a cyber search returns nurses and porters. Keep only its tech
    and graduate roles (other sites' jobs untouched) so the slow steps and the sheet skip the rest."""
    kept = []
    for j in jobs:
        if j.source == "NHS Jobs":
            classify(j, profile)
            if not (j.is_tech or j.is_graduate):
                continue
        kept.append(j)
    return kept, len(jobs) - len(kept)


def run(args) -> int:
    cfg = load_config(ROOT / "config.yaml")
    profile = load_profile(ROOT / (args.profile or cfg.get("profile", "profiles/taha.yaml")))
    started, today = datetime.now(), date.today()
    net = Net(ROOT / ".furas_cache.sqlite")

    have = {"Adzuna": bool(os.environ.get("ADZUNA_APP_ID") and os.environ.get("ADZUNA_APP_KEY")),
            "Reed": bool(os.environ.get("REED_API_KEY")), "Companies House": bool(os.environ.get("CH_API_KEY"))}
    for name, ok in have.items():
        if not ok:
            log.warning("%s key not set — skipped this run (see README for the free key)", name)

    searches = [args.role] if args.role else list(profile.get("daily_searches") or [])
    probe = Job(source="", source_id="", title=args.role or "")
    classify(probe, profile)
    everyday = bool(args.role) and probe.is_everyday

    jobs: list[Job] = []
    warnings: list[str] = []                     # source problems, shown in the workbook as well as the log
    totals = {"Adzuna": 0, "Reed": 0, "NHS Jobs": 0}  # jobs per source over every search
    for q, where in search_plan(profile, args):
        found = adzuna_search(net, cfg, q, where) + reed_search(net, cfg, q, where) + nhs_search(net, cfg, q, where)
        log.info("'%s'%s: %d jobs", q, f" near {where}" if where else " (UK-wide)", len(found))
        for j in found:
            totals[j.source] = totals.get(j.source, 0) + 1
        jobs += found
    enabled = {"Adzuna": have["Adzuna"] and cfg.get("adzuna", {}).get("enabled", True),
               "Reed": have["Reed"] and cfg.get("reed", {}).get("enabled", True),
               "NHS Jobs": cfg.get("nhs_jobs", {}).get("enabled", True)}
    for name, on in enabled.items():         # a working source never returns nothing for every search
        if on and searches and not totals[name]:
            warn(warnings, "%s returned 0 jobs for every search — check the API / key", name)
    if not args.role:
        jobs, dropped = drop_off_target_nhs(jobs, profile)
        log.info("NHS Jobs: %d off-target results dropped (not tech or graduate)", dropped)
    if not everyday:
        cp = career_pages(net, cfg, warnings)
        for j in cp:
            classify(j, profile)
        cp = [j for j in cp if (_matches(j, args.role) if args.role else j.is_tech)]
        log.info("Career pages: %d matching jobs", len(cp))
        jobs += cp
    inbox_files: list[Path] = []
    if not args.role:
        imported, inbox_files = read_inbox(ROOT / "inbox")
        jobs += imported

    unique_reed = reed_detail_order(list({j.source_id: j for j in jobs if j.source == "Reed"}.values()), profile)
    reed_details(net, cfg, unique_reed)          # before merging, while each job still has its Reed id
    for j in jobs:                               # copy details onto repeat copies from other searches
        if j.source == "Reed":
            d = next(r for r in unique_reed if r.source_id == j.source_id)
            j.description, j.apply_url, j.other_links = d.description, d.apply_url, d.other_links
            j.contract_type, j.contract_time, j.remote = d.contract_type, d.contract_time, d.remote
            j.snippet_only = d.snippet_only
    jobs = dedupe(jobs)
    enrich(jobs, net, cfg, profile)
    score_jobs(jobs, profile, today)
    Store(ROOT / ".furas.sqlite").upsert(jobs, today)

    out_dir = ROOT / cfg.get("output_folder", "output")
    run_info = {"today": today, "started": started, "searches": searches, "warnings": warnings,
                "sources": ", ".join(k for k, ok in {**have, "NHS Jobs": cfg.get("nhs_jobs", {}).get("enabled", True),
                                                     "Career pages": not everyday, "Inbox": bool(inbox_files)}.items() if ok)}
    if not args.role and cfg.get("market", {}).get("enabled", True):   # Market tab: daily runs only
        db = ROOT / ".furas.sqlite"
        snapshot(db, jobs, today, [s.lower() for s in profile.get("skills") or []])
        run_info["market"] = market_data(net, cfg)
        if (cfg.get("itjobswatch") or {}).get("enabled", False):
            run_info["itjobswatch"] = itjobswatch_data(net, cfg)
        run_info["insights"] = summarise(db, today, int(cfg["market"].get("snapshot_days", 30)))
    if args.role:
        safe = re.sub(r"[^\w\- ]", "", args.role).strip()
        path = write_workbook(out_dir / f"Search - {safe} - {today:%Y-%m-%d}.xlsx", jobs, [], profile, run_info)
    else:
        main = out_dir / "Furas Jobs.xlsx"
        path = write_workbook(main, jobs, read_applications(main), profile, run_info)
        archive(inbox_files, ROOT / "inbox")
        if cfg.get("alerts", {}).get("enabled", True) and not args.no_alerts:
            picked = pick_alerts(jobs, today, int(cfg.get("alerts", {}).get("max_per_run", 5)))
            notify(picked, today)
            log.info("Alerts sent: %d", len(picked))
    strong = sum(j.band == "Strong" for j in jobs)
    log.info("API search calls this run (cache hits included): Adzuna %d, Reed %d", API_CALLS["adzuna"], API_CALLS["reed"])
    log.info("Done: %d jobs (%d new, %d strong). Saved: %s", len(jobs), sum(j.new for j in jobs), strong, path)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Furas — UK job hunting engine")
    ap.add_argument("--role", help='Search one role now, e.g. "SOC analyst" or "receptionist"')
    ap.add_argument("--where", help="Town for the search (default: UK-wide for tech, home town for everyday roles)")
    ap.add_argument("--profile", help="Profile file, e.g. profiles/taha.yaml")
    ap.add_argument("--no-alerts", action="store_true")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s  %(levelname)-7s %(message)s", datefmt="%H:%M:%S")
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
