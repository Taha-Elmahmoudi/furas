# Furas: UK job hunting engine

Finds UK jobs for your profile every morning (or any role on request), ranks every job with a fit
score and the reasons, pulls out hard requirements (certifications, SC/DV clearance, years, right
to work), and writes one Excel workbook. Nothing is hidden: poor fits just rank lower and say why.

## Use it

Double-click **`Run_Furas.command`**:
- **1 = Daily search**: the searches in your profile → `output/Furas Jobs.xlsx`
- **2 = Search a role now**: any role (e.g. "SOC analyst", "project manager", "receptionist")
  → `output/Search - <role> - <date>.xlsx`. Tech and professional roles are searched UK-wide
  (Greater Manchester boosted); everyday roles near home, ranked by distance and pay.

**Every morning automatically:** double-click `install_daily_schedule.command` once. Furas then runs
at 07:00 (or when your Mac wakes after 07:00), updates `Furas Jobs.xlsx` and sends a notification
only for standout jobs (strong match posted today, or a graduate deadline within 7 days).
If the scheduled run can't open the Furas folder (macOS privacy settings), move the Furas folder
out of Desktop (e.g. to your home folder) and run the installer again.

## The workbook

| Tab | What's in it |
|---|---|
| New today | Jobs first seen this run, best fit first |
| All open jobs | Everything found, with score, salary, distance, requirements, why it fits / doesn't, apply link |
| Graduate schemes | Graduate / entry-level / early-careers roles, closing soonest first |
| Employers hiring | Employers with several tech roles open, with LinkedIn links to find the hiring manager / recruiter |
| My applications | Yours: add a row per application (yellow cells). Kept on every run |
| Read Me | How to read it |

Close the workbook before a run; if it's open, Furas saves `Furas Jobs (new).xlsx` instead.

## Free API keys (do this once)

| Key | Where | Lines to add to `~/.zshrc` |
|---|---|---|
| **Adzuna** | developer.adzuna.com → Register → your App ID and App Key | `export ADZUNA_APP_ID="..."` and `export ADZUNA_APP_KEY="..."` |
| **Reed** | reed.co.uk/developers/jobseeker → sign up → API key | `export REED_API_KEY="..."` |
| Companies House | already set up for LVS | `export CH_API_KEY="..."` |

Add each line in Terminal with `echo 'export NAME="value"' >> ~/.zshrc`. Without Adzuna/Reed, Furas
still runs using NHS Jobs (public feed, no key) and the employer career pages.

## Where jobs come from

Adzuna and Reed (APIs), NHS Jobs (public search feed), and employers' own career pages: Greenhouse,
Lever, Ashby, Pinpoint (NCC Group), SmartRecruiters (AJ Bell), Workable (Bridewell) and Workday
(Lloyds incl. graduate schemes, Barclays, PwC, Accenture, Darktrace, CrowdStrike, Thales, Leonardo, Sky).
Civil Service Jobs, Gradcracker and Salford Advantage have no feed: use their job-alert emails.

## Make it yours

- `profiles/taha.yaml`: home town, Greater Manchester places, daily searches, role groups, skills,
  graduate / senior words, everyday roles. **For a friend:** copy it to `profiles/<name>.yaml`, edit,
  and run `.venv/bin/python furas.py --profile profiles/<name>.yaml`.
- `config.yaml`: sources, limits, well-known employers, training providers, career pages (see the notes
  above the `career_pages` list for each system).

## Import a job list

Drop `.json` or `.csv` files into `inbox/`. Each daily run reads them, merges the jobs with the other
sources (de-duplicated, enriched and scored like the rest), then moves the files to `inbox/done/`.
Role searches (`--role`) leave the inbox alone, and a file that cannot be read stays put with a warning.

- **JSON:** `{"source": "Indeed", "jobs": [{"title": ..., "employer": ..., "location": ..., "salary_min": ...,
  "salary_max": ..., "posted": "YYYY-MM-DD", "closes": "YYYY-MM-DD", "description": ..., "apply_url": ...,
  "contract_type": ..., "remote": "remote" | "hybrid"}]}`. Only `title` is required.
- **CSV:** a header row with `title`, `employer` (or `company`), `location`, `salary` (free text like
  "£30,000 - £34,000" or "£30k"), `closing date` (YYYY-MM-DD or DD/MM/YYYY), `link` and `description`.

See `inbox/README.txt` for the details.

**Indeed:** in a Claude Code session with the claude.ai Indeed connector connected, say "run the Indeed
sweep". Claude searches Indeed for your daily searches, saves the jobs to `inbox/indeed-<date>.json` and
runs Furas (see `.claude/skills/indeed-sweep/SKILL.md`). It runs only when you ask, never on a schedule.

## Command line

```
.venv/bin/python furas.py                              # daily run
.venv/bin/python furas.py --role "GRC analyst"         # one role, UK-wide
.venv/bin/python furas.py --role receptionist --where Rochdale
.venv/bin/python -m pytest                             # tests
```

## Rules it follows

No scraping of Indeed, LinkedIn or any site that forbids it; only the official APIs and public job
feeds listed. Keys are kept in `~/.zshrc`, never in these files. Everything is cached, so re-runs are
quick and polite.

## Coming next (Phase 2)

Hiring manager names and verified emails (Apollo / Hunter + verifier), Google Jobs, the sheet on
your phone (Google Sheets), weekly summary. Parked idea: a tailored CV per job (see docs/).

## Check the scoring against your own judgement

There is no ground truth for the score, so make one: label a sample of jobs by hand and keep it.

```
.venv/bin/python labels.py export            # adds ~80 jobs across every band to labels/labels.csv
.venv/bin/python labels.py check             # how often Strong is right, and the worst misses
```

`export` picks jobs from the newest `output/Furas Jobs*.xlsx` (about 30% Strong, 30% Good, 25% Stretch,
15% Low, so you judge both ends) and appends them to `labels/labels.csv`, skipping ones already there.
Open the CSV, read each job and type `apply`, `maybe` or `no` in the `label` column (`note` is optional).
`check` matches your labels to the current workbook and prints, per band, how many you said apply / maybe /
no, the precision of Strong (apply / all Strong), the recall (apply in Strong or Good / all apply), and the
misses to tune `score.py` with: jobs you would apply to that scored Stretch or Low, and Strong jobs you
said no to. Labels survive re-runs (jobs are matched by employer + title + town), so run `check` after
every scoring change; aim for 50-100 labelled jobs.
