# Furas — job-hunting engine (design)

*Written 2 Nov 2026 for Taha. Built by Claude in phases; this document covers what Phase 1 must do
and what comes after.*

## 1. Why

Taha graduated ~2 months ago (MSc Cyber Security, Threat Intelligence & Forensics, University of
Salford; BSc Business & IT). Furas is his own tool to **find UK job opportunities faster and better
than applying through job boards alone**: see good jobs early, see every tech job (nothing hidden),
know the hard requirements up front, and reach the hiring manager directly.
Later it should also work for friends in other industries (one profile per person).

## 2. Goals

1. **Search** UK jobs from legal sources in two ways:
   - **Every morning (automatic):** the roles in the profile — cyber/tech first.
   - **On request, any time:** any role Taha asks for — tech, professional (e.g. project manager,
     analyst, consultant) or everyday (e.g. receptionist) — e.g. double-click the launcher and type
     "data analyst", or `python furas.py --role "IT project manager"`. Same ranking, details and
     sheet; results go to their own tab/file so the daily sheet stays clean. Tech and professional
     roles are ranked UK-wide (Greater Manchester boosted); everyday roles by distance + pay.
2. **Report every tech job.** Nothing is filtered out; jobs that don't fit are ranked lower with a
   plain-English "why it doesn't fit" note.
3. **Rank** with a fit score and the reasons behind it:
   - Tech roles and other high-value roles: UK-wide; **Greater Manchester gets a boost**, remote /
     hybrid counts as Manchester-friendly; distance never hides a job.
   - Everyday roles: distance from Oldham + pay.
   - Signals: match to target roles and skills (threat intel, SOC, DFIR, GRC, graduate schemes),
     salary vs similar roles, perks, employer size/name, freshness (posted in last 24–48 h).
4. **Extract hard requirements** from each job description into columns: certifications
   (Security+, CompTIA, CISSP, CEH, OSCP…), security clearance (SC / DV / BPSS / NPPV), years of
   experience, degree, right to work / sponsorship, driving licence. Information, not filters.
5. **Flag "worth relocating"**: high pay vs similar roles, good perks, well-known employer.
6. **Give the apply link** (employer's own page where possible) and full job details.
7. **Employer intelligence**: match employers to Companies House (number, size, age, accounts);
   "hiring spree" = employers with several tech roles open.
8. **Daily output** `Furas Jobs.xlsx` with tabs: New today · All open jobs · Graduate schemes
   (deadline + days left) · Employers hiring · My applications (user fills in status / dates) ·
   Read Me. Seen and applied jobs are remembered between runs.
9. **Alerts** only for standouts: high fit and posted today, or a graduate-scheme deadline within
   7 days (macOS notification; phone later). Weekly summary.

## 3. Non-goals (now)

- Applying automatically, or sending emails automatically.
- A web or phone app (Phase 3 at the earliest).

## 4. Anti-goals (failure even if it "works")

- Silently dropping a tech job.
- Alert spam (more than a handful a day).
- Scraping Indeed, LinkedIn or any site that forbids it; anything that could get Taha's accounts
  banned.
- Paid services switched on without Taha choosing them; spend without per-run caps.

## 5. Data sources

| Phase | Source | Gives | Access |
|---|---|---|---|
| 1 | **Adzuna API** | UK jobs aggregated from many boards; title, company, location + lat/long, salary (sometimes estimated), contract type/time, created date, description snippet, redirect (apply) URL | Free key (app_id + app_key) — Taha to register |
| 1 | **Reed API** | UK jobs; salary min/max, location, expiry date, graduate flag, full description on detail call, job URL | Free key — Taha to register |
| 1 | **Career-page feeds** (Greenhouse, Lever, Workable, Ashby public JSON) for a watchlist of employers | Direct postings, often earliest | Free, no key |
| 1 | **Companies House** | Employer facts | Existing key (CH_API_KEY) |
| 1 | **postcodes.io** | Postcode / place → lat/long for distance | Free, no key |
| 2 | Google Jobs via SerpApi | Jobs from across the web incl. Indeed/LinkedIn listings | Paid (small free tier) |
| 2 | Apollo / Hunter + a verifier | Hiring manager name, title, verified email, LinkedIn URL | Paid; capped per run |

## 6. How it gets made (Claude's calls unless marked)

- **Python 3.12**, its own virtual environment in `~/Desktop/Furas/.venv`. Same style as the LVS
  Lead Engine (one script + config, cache, rate limits, double-click launcher). Reuse proven code
  where it helps (Companies House matching, Excel styling) by copying, not linking, so the two
  projects stay independent.
- **Settings in YAML**: `config.yaml` (sources, keys from env vars, caps, schedule) and
  `profiles/taha.yaml` (home town, qualifications, target roles, skills keywords, salary targets,
  everyday roles to watch). Friends = more profile files.
- **SQLite** store of every job seen (dedupe across sources by employer + title + location; first
  seen date; applied status synced from the sheet).
- **Schedule**: macOS launchd job at 07:00; launcher `Run_Furas.command` for a manual run.
- **Folder layout**: `Furas/` → `furas.py`, `config.yaml`, `profiles/`, `output/` (sheets),
  `docs/`, `.venv`, `.furas.sqlite`.

## 7. Phases

- **Phase 1 (now, free):** sources Adzuna + Reed + career-page watchlist; Companies House matching;
  ranking, requirements, relocation flag; sheet with all tabs; memory between runs; macOS alerts;
  daily schedule.
- **Phase 2:** hiring manager contacts (Apollo/Hunter + verifier), Google Jobs, Google Sheets on
  the phone, weekly email summary, salary benchmarks over time.
- **Phase 3:** friends' profiles made easy, AI-written outreach notes per job, simple app.

**Parked idea (not planned yet — Taha will ask for it):** tailored CV per job. Read the job post,
pull out ATS keywords and requirements, score Taha's master CV against them (keywords matched /
missing), and generate an ATS-friendly Word + PDF CV (and optional cover letter) from his real CV,
then open the apply page. Never invent skills, jobs or certifications — only reorder, rephrase and
highlight; missing keywords are shown as gaps. Taha does the final upload himself.

## 8. Left to the builder

Exact scoring weights (start simple, tune with Taha after the first runs); the list of
"well-known employers" and career-page watchlist (start with major UK cyber/tech graduate
employers, editable in config); which description phrases count as each requirement.

## 9. Needed from Taha before the first real run

Free Adzuna and Reed API keys (setup steps provided at build time).
