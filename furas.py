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
from models import Job, load_config, load_profile
from net import Net
from score import score_jobs
from sheet import read_applications, write_workbook
from sources import adzuna_search, career_pages, nhs_search, reed_details, reed_search, warn
from store import Store, dedupe

ROOT = Path(__file__).resolve().parent
log = logging.getLogger("furas")


def _matches(job: Job, role: str) -> bool:
    words = [w for w in re.findall(r"[a-z0-9+]+", role.lower()) if len(w) > 2]
    return all(w in job.title.lower() for w in words)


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
    where = args.where or (profile.get("home", {}).get("town", "") if everyday else "")

    jobs: list[Job] = []
    warnings: list[str] = []                     # source problems, shown in the workbook as well as the log
    totals = {"Adzuna": 0, "Reed": 0, "NHS Jobs": 0}  # jobs per source over every search
    for q in searches:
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

    unique_reed = list({j.source_id: j for j in jobs if j.source == "Reed"}.values())
    reed_details(net, cfg, unique_reed)          # before merging, while each job still has its Reed id
    for j in jobs:                               # copy details onto repeat copies from other searches
        if j.source == "Reed":
            d = next(r for r in unique_reed if r.source_id == j.source_id)
            j.description, j.apply_url, j.other_links = d.description, d.apply_url, d.other_links
            j.contract_type, j.contract_time, j.remote = d.contract_type, d.contract_time, d.remote
    jobs = dedupe(jobs)
    enrich(jobs, net, cfg, profile)
    score_jobs(jobs, profile, today)
    Store(ROOT / ".furas.sqlite").upsert(jobs, today)

    out_dir = ROOT / cfg.get("output_folder", "output")
    run_info = {"today": today, "started": started, "searches": searches, "warnings": warnings,
                "sources": ", ".join(k for k, ok in {**have, "NHS Jobs": cfg.get("nhs_jobs", {}).get("enabled", True),
                                                     "Career pages": not everyday, "Inbox": bool(inbox_files)}.items() if ok)}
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
