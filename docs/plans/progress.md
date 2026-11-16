# Ledger — plan: docs/plans/2026-11-02-furas-phase1.md
Ruling: no git repo; progress tracked here instead of commits — user hasn't asked for git — cost if wrong: no history
Task 1: complete (tests: pytest tests/test_models.py -> 2 passed)
Task 2: complete (tests: pytest tests/test_sources.py -> 5 passed)
Task 2: Ruling: watchlist trimmed to feeds that answer (Darktrace, Cleo not on these systems) and 7 added — cost if wrong: some employers missed, editable in config
Task 3: complete (tests: pytest tests/test_enrich.py -> 5 passed)
Task 3: Ruling: physical-security titles (guard, SIA, CCTV) are not tech unless they say cyber/IT — avoids 'security' false matches — cost if wrong: a few physical roles misfiled
Task 4: complete (pytest tests/test_score.py -> 6 passed)
Task 5: complete (pytest tests/test_store_sheet.py -> 4 passed)
Task 6: Ruling: alerts.py written before its test was run (TDD order slip); test written and passing after — cost if wrong: none found
Task 6: Ruling: New York matched 'York' and Lever country ignored — fixed with tests; 'staff/sr/vp' added as senior words
Task 6: Ruling: career-page employers skip Companies House (short brand names matched wrong companies, e.g. Elastic -> a recruiter) — cost if wrong: no CH facts for those 13 employers
Task 6: complete (pytest -> 26 passed; full run with career pages + CH OK; launcher role search OK)
Final review: self-review (no subagent tool) — found & fixed Reed details lost on merged duplicates (not covered by a test: needs a Reed key)
Phase 2 step 1 (2026-11-09): Adzuna + Reed keys live; first real run 1132 jobs in 6m47s (cached re-run ~1 min)
Step 1 fixes from real data (34 tests pass): contract day/hourly rates no longer count as high pay; paid training-course adverts (title, "course fees"/"job guarantee" wording, config training_providers) -25; same advert in 3+ towns collapses to one row (1132 -> 727 rows); Reed day rates shown as /day; Reed detail calls 150 -> 300
Ruling: bands retuned to Strong 60 / Good 45 / Stretch 30 after the first real run (top score was 68, so 70 gave 0 Strong) — cost if wrong: too many or too few Strong alerts, one line in score.py
Gov/internships + new employers (2026-11-09, 45 tests pass): NHS Jobs search_xml source; daily searches + "cyber security internship", "technology graduate internship"; "may be for current students only" flag (-15); career pages + Pinpoint (NCC), SmartRecruiters (AJ Bell), Workable (Bridewell), Workday x10 (POST /wday/cxs list + cached detail pages, search_suffix "United Kingdom" for global sites); config-only adds Auto Trader, THG, Matillion, Sophos; cyber: true employers count non-sales roles as cyber; NHS clinical "forensic" roles excluded. Real run: 1237 jobs, 28 Strong; career pages 78 -> 294; first Workday run ~9.5 min, cached runs seconds.
Ruling: Workday detail pages capped (40, 60 for global sites) and cached 72h to stay polite — cost if wrong: a few UK roles missed at big employers
Oracle Recruiting Cloud reader (2026-11-09, 47 tests): Co-op + Bank of England via recruitingCEJobRequisitions (URL built by hand so the finder's ; , = survive) + capped cached detail calls for town/closing date/pay. SuccessFactors (EY, BT, BBC, HSBC, QinetiQ): robots.txt disallows /services/ (RSS + JSON API) -> plan a sitemap + job-page reader instead.
Teamtailor jobs.json reader (Pentest People/Worknest Secure) + WordPress jobs API reader (BAE: filters UK x cyber/security/IT/consulting and UK x graduate/placement/internship); 'business development' counted as non-tech for cyber: true employers. 49 tests; real run 1252 jobs, 30 Strong, 24 career-page employers. KPMG skipped (robots.txt blocks all but page 1): use email alerts. Next: one sitemap + job-page reader for SuccessFactors (EY, BT, BBC, HSBC, QinetiQ; /services/ is robots-disallowed) and Kroll (__NEXT_DATA__).
Inbox import (2026-11-09, built by a subagent, reviewed): importer.py reads inbox/*.json|*.csv on daily runs, merged before dedupe, files moved to inbox/done/ after the workbook is written; bad files are skipped and left in place. 56 tests. E2E check with a sample Indeed file: the duplicate merged as 'Reed + Indeed', the new job was scored, the file was archived; the job memory and workbook were restored afterwards. Indeed sweep = project skill .claude/skills/indeed-sweep (user-triggered only; the connector is beta and its terms are unclear on automation). Live connector test pending a new session.

## 2026-11-12: Fable review (claude.ai) applied
- Rulings adopted: apply before building; step 7 split (fact extraction with quoted evidence first, rules keep scoring; documents later, from a "fact bank" of real experience); step 6 before step 4; ghost jobs rank lower + labelled, never dropped; SQLite becomes the single record (step 8), Excel/Telegram/Sheet are views; Telegram starts with plain messages, buttons later; park friends' profiles and Phase 3.
- Built (3 parallel agents + follow-up): disqualifier caps (students-only / 5+ yrs / senior titles / must-already-hold clearance -> Low; 3-4 yrs -> Stretch max); clearance_held vs obtainable + uk_nationality extraction; zero-job warnings per source and per career page into run_info["warnings"]; same-source different-id postings stay apart unless wording identical; career-page apply link wins on merge; labels.py export/check for hand-labelled ground truth. 78 tests.
- Checked, no change needed: launchd keys (run_daily.sh sources ~/.zshrc); store never marks jobs closed; dissertation wording was wrong only in the overview doc (fixed).
- Run after: 1,326 jobs, 31 Strong; Co-op BISO no longer Strong.
- Open: "Encrytpedge Labs" internships x4 at Strong 73-76 flagged contract: suspect, a step-4 case. "Executive Strategist" (CrowdStrike) Strong 62: senior-word gap; leave to labelling.

## 2026-11-13: Step 2 done (daily schedule)
- Project moved from ~/Desktop/Furas to ~/Furas: macOS blocked the launch agent from reading Desktop ("Operation not permitted"). User chose the move over giving bash Full Disk Access.
- Schedule installed (com.furas.daily, 07:00), test-triggered via launchctl: full run 1,336 jobs, 216 new, 41 Strong, no source warnings. Took ~18 min with expired caches (career pages ~8.5 min).
- .venv script shebangs repointed to the new path.

## 2026-11-15: Market tab
- New: market.py (Adzuna history / histogram / top_companies per role x area, cached a week), insights.py (daily job_snapshots table in .furas.sqlite + 30-day summary: skills, certs, salary by role type, graduate median, employer 7-day trend), itjobswatch.py (ITJobsWatch summary stats per role/skill, UK + North West; CC BY-NC-SA 4.0, personal use, attributed; robots.txt allows /jobs/). Market tab in sheet.py; wired into daily runs only. 101 tests.
- ITJobsWatch URL quirks: area "north west" (space), skills use site spellings (CompTIA SecurityPlus, Azure Sentinel); skill pages label jobs "Permanent jobs citing X".
- First real run: graduate median (own data) GBP 36,500 from 161 jobs; ITJobsWatch SOC Analyst UK median 55k (+29%), 147 jobs vs 48 last year.

## 2026-11-16: Coverage check + search fixes
- Coverage measured: Adzuna 77% of title-matching ads (208/270, 14 days); Reed Manchester 15mi relevant titles 51% (39/76); Indeed connector spot check 0/4 (Trupanion, bet365, Interactive Investor, Capita); connector returns only 1-3 results per search.
- Causes: 100 cap per search; broad "cloud security" any-word noise (2/37 caught); UK-wide-only searches crowd out local jobs; missing titles.
- Built (2 parallel agents, reviewed): results_per_search 250 (Adzuna + Reed); adzuna.title_only_terms [cloud security]; furas.search_plan() adds a local pass near profile local_search_where (Manchester) on daily runs; 4 new daily_searches (cyber security engineer, service desk analyst, 1st line support, vulnerability analyst); sources.API_CALLS counter logged at end of run. 113 tests.
- Open: re-measure coverage after the next real run; watch Adzuna free-tier quota (~250/day, approximate) in the log line.
- Scoring fixes from the iProov job (Strong 65 despite "2-3 years"): Adzuna gives a ~500-char snippet, so years were never seen. Fixed: Job.snippet_only (Adzuna description ending in an ellipsis) caps at 59 / Good with a "full advert not read" note, cleared when merged with a full-text copy; _remote needs a working-pattern phrase in long text ("secure remote onboarding" gave +12); pay figures under 10 dropped (Adzuna "£0-£5" showed as £5/hr); job_key strips a trailing "at <employer>"; a "UK"-only copy merges into the single real-town copy of the same employer + title when from another site or same wording. 122 tests. Replay of the real iProov adverts: one row, Waterloo, £40-45k, Stretch 40 (before employer bonuses).
- Efficiency review fixes: Reed full adverts fetched target roles first (furas.reed_detail_order) and max_detail_calls now caps NEW requests only (Net.has checks the cache); Reed search results start snippet_only and are capped at Good until the full advert is read. Replay on today's data: tech Reed jobs with the full advert 298 -> 525 of 525. NHS Jobs results that are neither tech nor graduate are dropped before the slow steps (furas.drop_off_target_nhs; 435 of 700 raw results today); daily runs only. Tests use profiles/example.yaml so a fresh checkout passes (128 + 1 skipped without the personal profile). 129 tests.
