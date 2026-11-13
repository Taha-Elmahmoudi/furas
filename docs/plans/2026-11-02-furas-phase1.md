# Furas Phase 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A free, daily UK job search for Taha (plus on-demand searches for any role) that ranks every
job with a fit score and reasons, pulls out hard requirements, matches employers to Companies House
and writes one Excel workbook with alerts for standouts.

**Architecture:** Small focused Python modules: sources fetch and normalise jobs into one `Job`
shape; enrich adds distance, employer facts, requirements and score; a SQLite store remembers jobs
between runs; the sheet module writes the workbook. `furas.py` is the command line, and a
double-click launcher wraps it.

**Tech Stack:** Python 3.12 (own `.venv`), requests, PyYAML, openpyxl, pytest. Free APIs: Adzuna,
Reed, Greenhouse / Lever / Ashby public job feeds, Companies House, postcodes.io.

**Spec:** `docs/2026-11-02-furas-design.md`

## Global Constraints

- No scraping of Indeed, LinkedIn or any site that forbids it. Only the APIs and public feeds listed.
- Never drop a tech job: every fetched tech job appears in "All open jobs", even with a low score.
- API keys only from environment variables (`ADZUNA_APP_ID`, `ADZUNA_APP_KEY`, `REED_API_KEY`,
  `CH_API_KEY`), loaded from `~/.zshrc` by the launcher. Never written into project files.
- Every source is optional: a missing key or a failing API logs a warning and the run continues.
- All HTTP is cached (SQLite) and rate-limited; Reed detail lookups capped per run (`reed.max_detail_calls`, default 150).
- Greater Manchester boost for tech / high-value roles; distance from Oldham + pay for everyday roles.
- Alerts: at most 5 per run.
- Output: `output/Furas Jobs.xlsx` (daily) and `output/Search - <role> - <YYYY-MM-DD>.xlsx` (on demand). Arial font throughout.

## Review Focus

1. A job with no salary, no location or no description must still appear, scored without crashing; missing data is "unknown", never a penalty.
2. The same job from Adzuna and Reed must appear once (dedupe on normalised employer + title + town).
3. If `Furas Jobs.xlsx` is open in Excel, saving must not crash or lose the run: write `Furas Jobs (new).xlsx` and say so.
4. Rows Taha typed into "My applications" must survive every run unchanged.
5. With no Adzuna/Reed keys at all, the run still finishes using the career-page feeds and says which sources were skipped.

---

### Task 1: Project setup, config, profile, Job model

**Files:**
- Create: `requirements.txt`, `config.yaml`, `profiles/taha.yaml`, `models.py`, `tests/test_models.py`

**Interfaces:**
- Produces: `@dataclass Job` in `models.py` with fields `source, source_id, title, employer, location, lat, lon, salary_min, salary_max, salary_estimated, contract_type, contract_time, posted (date|None), closes (date|None), description, apply_url, category, remote ('remote'|'hybrid'|'' )`, plus enrichment fields `key, is_tech, is_graduate, is_everyday, distance_km, in_gm, company_number, employer_size, is_agency, requirements (dict), score (int), band (str), reasons (list[str]), misfit (list[str]), relocate (bool), high_pay (bool), first_seen (date|None), new (bool)`.
- Produces: `load_config(path) -> dict`, `load_profile(path) -> dict` in `models.py`.
- Produces: `job_key(job) -> str` = normalised `employer|title|town` (lower case, punctuation removed, "ltd/limited/plc" dropped).

- [ ] Step 1: create `.venv` with `/Users/tahaatig/Desktop/LVS Trading /.venv/bin/python3.12 -m venv .venv`; install requirements (`requests pyyaml openpyxl pytest`).
- [ ] Step 2: test `test_job_key_dedupes` — `job_key` of ("Acme Ltd", "SOC Analyst", "Manchester, Greater Manchester") equals that of ("ACME LIMITED", "SOC analyst", "Manchester"); differs for a different town.
- [ ] Step 3: implement models; profile holds home `Oldham`/`OL1 1AA`, GM towns list, role groups (threat intel, SOC, DFIR, GRC, pen testing, cloud security, IT support / tech), skills, level words, daily searches, everyday roles; config holds sources, caps, well-known employers, career-page watchlist.
- [ ] Step 4: run `pytest tests/test_models.py -v` → PASS.

### Task 2: HTTP cache and sources (Adzuna, Reed, career pages)

**Files:**
- Create: `net.py`, `sources.py`, `tests/test_sources.py`, `tests/fixtures/*.json`

**Interfaces:**
- Consumes: `Job`.
- Produces: `class Net(cache_path)` with `get_json(url, params=None, auth=None, ttl_hours=12) -> dict|list|None` (cache, retries on 429/5xx, None on failure).
- Produces: `adzuna_search(net, cfg, what, where='', max_days=14) -> list[Job]`, `reed_search(net, cfg, keywords, location='', graduate=False) -> list[Job]`, `reed_details(net, cfg, jobs) -> None` (fills full description, contract type, apply URL), `career_pages(net, cfg) -> list[Job]` (Greenhouse, Lever, Ashby; UK / remote jobs only).
- Produces: `parse_adzuna(item) -> Job`, `parse_reed(item) -> Job`, `parse_greenhouse(item, employer)`, `parse_lever(item, employer)`, `parse_ashby(item, employer)`.

- [ ] Step 1: tests with saved sample JSON: Adzuna item → salary, lat/lon, `salary_estimated` from `salary_is_predicted`, posted date; Reed item → dates parsed from dd/mm/yyyy, closes set; Lever item → posted from ms timestamp, remote from `workplaceType`; missing fields → None (Review Focus 1).
- [ ] Step 2: implement; skip a source with a warning when its key is missing (Review Focus 5).
- [ ] Step 3: live check (keys permitting): career-page watchlist tokens respond; drop tokens that 404.
- [ ] Step 4: `pytest tests/test_sources.py -v` → PASS.

### Task 3: Enrichment — classification, distance, requirements, employer facts

**Files:**
- Create: `enrich.py`, `tests/test_enrich.py`

**Interfaces:**
- Consumes: `Job`, `Net`, profile, config.
- Produces: `classify(job, profile) -> None` (is_tech, is_graduate, is_everyday, remote), `extract_requirements(text) -> dict` with keys `certs (list), clearance (str), years (int|None), degree (bool), right_to_work (str), driving (bool)`, `geocode(net, place) -> (lat, lon)|None` via postcodes.io (cached), `set_distance(job, net, profile)`, `match_employer(net, cfg, name) -> dict|None` (Companies House; exact normalised-name match only; returns number, size, age, sic, agency flag).

- [ ] Step 1: tests — `extract_requirements("Must hold SC clearance and CompTIA Security+, 3+ years in a SOC")` → clearance `SC`, certs contains `Security+`, years 3; "eligible for DV" → `DV`; no matches → empty values; "must have the right to work in the UK, no sponsorship" → right_to_work `no sponsorship`.
- [ ] Step 2: test `classify` — "Graduate Cyber Security Analyst" is tech + graduate; "Receptionist" is everyday; "Remote" in location → remote.
- [ ] Step 3: implement; agency = SIC 78109/78200/78300 or name contains recruit/staffing/resourcing.
- [ ] Step 4: `pytest tests/test_enrich.py -v` → PASS.

### Task 4: Scoring, bands, reasons, relocation flag

**Files:**
- Create: `score.py`, `tests/test_score.py`

**Interfaces:**
- Consumes: enriched `Job` list, profile.
- Produces: `score_jobs(jobs, profile, today) -> None` (sets score 0–100, band `Strong ≥70 / Good 50–69 / Stretch 30–49 / Low <30`, reasons, misfit, high_pay, relocate).

Rules (builder may tune weights): role match up to 40 (title) + up to 15 (skills in description); entry/graduate +10, senior/lead/principal/head −15 with misfit "senior role"; tech / high-value: GM +15, remote/hybrid +12; everyday: distance 0–25 (closer = more), unknown distance 0; salary top quartile of the same role group in this run +10 (`high_pay`); posted ≤ 2 days +8; well-known employer or full/group accounts +5; misfit notes for clearance DV, years ≥ 3, agency. `relocate` = not in GM and not remote and (high_pay or well-known or graduate).

- [ ] Step 1: tests — GM graduate SOC role outscores the same role in Bristol; Bristol role still scored and present; senior role gets misfit "senior role"; job without salary/location scores without error (Review Focus 1); high-paid London role gets `relocate`.
- [ ] Step 2: implement; Step 3: `pytest tests/test_score.py -v` → PASS.

### Task 5: Store and the workbook

**Files:**
- Create: `store.py`, `sheet.py`, `tests/test_store_sheet.py`

**Interfaces:**
- Produces: `Store(path)`: `upsert(jobs, today) -> None` (sets first_seen / new), `dedupe(jobs) -> list[Job]` (Review Focus 2; keeps the richest record, merges apply links).
- Produces: `read_applications(xlsx_path) -> list[list]` and `write_workbook(path, jobs, applications, profile, run_info) -> Path` (tabs: New today · All open jobs · Graduate schemes · Employers hiring · My applications · Read Me; returns the path actually written — `(new)` file if locked, Review Focus 3).

- [ ] Step 1: tests — dedupe merges Adzuna + Reed copies; applications rows written, re-read, unchanged after a second write (Review Focus 4); locked target → `(new)` path returned.
- [ ] Step 2: implement (Arial, header style, dropdown Status `Applied/Interview/Offer/Rejected/No reply`, hyperlinks, freeze panes, filters).
- [ ] Step 3: `pytest tests/test_store_sheet.py -v` → PASS.

### Task 6: Command line, alerts, launcher, daily schedule

**Files:**
- Create: `furas.py`, `alerts.py`, `Run_Furas.command`, `install_daily_schedule.command`, `README.md`, `tests/test_alerts.py`

**Interfaces:**
- Consumes: everything above.
- Produces: `python furas.py` (daily profile searches → `Furas Jobs.xlsx`), `python furas.py --role "data analyst" [--where Manchester]` (on-demand file), `--profile profiles/<name>.yaml`, `--no-alerts`.
- Produces: `pick_alerts(jobs, today, limit=5) -> list[Job]` (Strong band and posted today, or graduate scheme closing within 7 days) and `notify(jobs)` (macOS `osascript display notification`).

- [ ] Step 1: test `pick_alerts` returns ≤ 5, includes a closing-in-5-days graduate scheme, excludes Low band.
- [ ] Step 2: implement CLI; `install_daily_schedule.command` writes a launchd agent for 07:00 only when Taha runs it.
- [ ] Step 3: full run with whatever keys exist; open the workbook and check tabs, links, no missing tech jobs.
- [ ] Step 4: `pytest -v` → all PASS.
