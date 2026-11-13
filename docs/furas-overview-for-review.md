# Furas: project overview for review

**Status as of 12 November 2026:** about 40% of the agreed plan is built.

## What I'd like from the reviewer
Please review the design, priorities and roadmap below, and tell me:
1. Is the build order right for landing a graduate cyber security job quickly?
2. What important gaps, risks or weak spots are there, especially in scoring and job quality?
3. What would make this much more effective, within the rules in section 2?

## 1. What Furas is
Furas is my personal UK job-hunting engine. It runs locally on my Mac as a Python 3.12 command-line app of about 1,450 lines, with 56 automated tests that all pass.

It gathers jobs from many legitimate sources and removes duplicates and junk. Then it scores every job against my profile, explains why, and writes one Excel workbook.

**Who it's for:**
- **Me:** an MSc Cyber Security graduate (University of Salford) living in Oldham, Greater Manchester, whose dissertation was on machine-learning detection of malicious DNS-over-HTTPS (DoH) traffic.
- **The roles:** entry-level and graduate cyber jobs (SOC analyst, GRC, security analyst, graduate schemes, internships), plus related IT roles.
- **Visa:** I don't need sponsorship.
- **Other users:** it supports other people's profiles too, so friends can use it for any role, including everyday jobs searched near home.

**Goal:** a "lethal" job-getting tool. It should find more of the right jobs sooner than anyone else, rank them honestly, and later help me apply well.

## 2. Ground rules (fixed)
- Official APIs, public feeds and employers' own job sites only.
- No scraping of LinkedIn, Indeed or any site that forbids it.
- No getting around bot checks.
- Robots.txt is respected.
- No auto-applying, and no invented experience in CVs.
- API keys live only in `~/.zshrc`, never in project files.
- The Indeed connector is used only when I ask, in a live Claude session, never on a schedule.

## 3. What it does now

### Sources
| Source | How |
|---|---|
| Adzuna, Reed | Official APIs (free keys). Reed also gives full descriptions |
| NHS Jobs | Public XML search feed |
| 24 employers' own career sites | Their job systems' public endpoints: Workday ×10, Greenhouse, Lever, Ashby, Pinpoint, SmartRecruiters, Workable, Oracle Recruiting ×2, Teamtailor, and BAE's WordPress jobs API |
| Inbox folder | Any `.json` or `.csv` job list dropped into `inbox/` is merged in, then archived |
| Indeed | A Claude Code skill: Claude searches Indeed through the official claude.ai Indeed connector, writes a file to the inbox, then runs Furas |
| Companies House | Employer facts: size, age, whether it's an agency |

The 24 employers include Lloyds (including graduate schemes), Barclays, PwC, Accenture, NCC Group, Darktrace, CrowdStrike, Sophos, Thales, Leonardo, BAE Systems, Sky, Bank of England, Co-op, Auto Trader, THG, AJ Bell, Bridewell and Pentest People.

### Processing
- **Searches:** a list of daily searches from my profile, including cyber roles, graduate roles and internships.
- **De-duplication across sources:** the same job found in several places becomes one row, for example "Reed + Indeed". An advert posted in 3+ towns becomes one row reading "…, +N other places".
- **Classification:**
  - role group (SOC, GRC, pentest and so on)
  - tech or not tech
  - graduate or entry level
  - everyday role
  - physical security or clinical roles, excluded as false matches
  - roles at specialist cyber firms counted as cyber
- **Requirements pulled out by keyword and regex:**
  - certifications (Security+, CISSP, OSCP and others)
  - clearance level (BPSS, SC, DV, NPPV)
  - years of experience
  - degree
  - right to work and sponsorship
  - driving licence
  - "current students only"
- **Quality flags:**
  - Paid training-course adverts disguised as jobs (provider list and wording): −25.
  - Contract day or hourly rates: kept out of the salary comparison so they don't look like £150k jobs.
  - Students-only roles: −15.
  - Recruitment agencies: flagged.
- **Distance:** from home via postcodes.io, plus a Greater Manchester flag.
- **Score (0–100):** rule-based, from role fit, level, location, pay, skills, requirements and freshness. Bands are Strong 60+, Good 45+, Stretch 30+, Low. Every job shows "why it fits / why not". Nothing is hidden: poor fits just rank lower.
- **Caching and job store:** results are cached in SQLite to keep re-runs polite. A job store tracks when each job was first seen, to mark "new today".

### Output
- **Excel workbook** with these tabs:
  - New today
  - All open jobs
  - Graduate schemes (closing soonest first)
  - Employers hiring (with LinkedIn search links)
  - My applications (my notes, kept between runs)
  - Read Me
- **Mac notifications** for standout jobs only.
- **Role search on request:** `--role "SOC analyst"` searches UK-wide; everyday roles are searched near home.

### Latest real run
1,252 jobs, 30 Strong, 101 in Greater Manchester, from all the career sites. A cached re-run takes seconds to about a minute. The first full run takes about 10 minutes.

### Known weaknesses
- **Keyword scoring can't read meaning.** "You'll have proven experience running a SOC" isn't caught as an experience requirement. Example: Co-op's BISO role was rated Strong, though it clearly wants experience. The planned fix is AI scoring (step 7).
- **It only runs when I start it.** The schedule isn't installed yet.
- **Output is desktop-only.** Nothing reaches my phone.
- **No ghost or scam job detection yet,** beyond the training-ad and agency flags.
- **Gradcracker, Salford's careers platform (Advantage), Civil Service Jobs, KPMG and LinkedIn have no allowed feed.** They're planned through job-alert emails.

## 4. The roadmap (9 steps)
| # | Step | Status |
|---|---|---|
| 1 | Adzuna + Reed APIs, with fixes from real data | ✅ Done |
| 2 | Daily 07:00 run (macOS launchd) | 🟡 Built; I still need to run the installer |
| 3 | Telegram alerts with Apply / Save / Skip buttons | ⬜ Needs a bot token |
| 4 | "Real?" column for ghost and scam jobs, and a "Sponsor" column | 🟡 Researched |
| 5 | More employer career sites | 🟡 24 done. Left: EY, BT, BBC, HSBC, QinetiQ, Kroll, through a sitemap and job-page reader. KPMG via email only |
| 6 | Job-alert email readers through the Gmail API | ⬜ Gmail account to be chosen |
| 7 | Claude API scoring, plus a tailored CV, cover letter and interview prep per job | ⬜ Needs an API key and my CV |
| 8 | Tracking: Gmail replies update application status, deadlines go to Google Calendar, a Google Sheet for phone access | ⬜ |
| 9 | Cloud runs on GitHub Actions, plus a weekly report | ⬜ |

**Step 4 detail:**
- **"Real?" column:** scores each job on several signals:
  - days open
  - repeat postings
  - dead apply links
  - vague or "pipeline" wording
  - employer health on Companies House
  - whether a salary is shown
  - I choose in settings whether suspect jobs rank lower or are dropped.
- **"Sponsor" column:** reads the Home Office register of licensed sponsors from the GOV.UK Content API. It's shown for information only, and only for profiles that need a visa; it's off for me.

**Step 7 detail:**
- **Scoring:** a cheap model gives each new job a fit score with reasons, including experience written in plain sentences.
- **Documents:** for jobs I pick, a better model writes a tailored CV, cover letter and interview prep, using only my real experience.
- **Cost:** estimated at about £1–3 per 100 jobs.

**Phase 3 ideas:**
- a "hiring soon" radar from employer signals
- a skills-gap report from the requirements across all jobs, with portfolio project ideas
- a contacts and follow-up tracker
- mock interviews

## 5. Urgent real-world deadlines
These dates are from partly third-party sources and still need checking.

**Closing:**
- HSBC Engineering Graduate (Sheffield): 15 Nov
- Barclays Technology Cyber & Security graduate scheme (Knutsford): 28 Nov
- Lloyds Cyber Security Engineer graduate scheme (Manchester): 29 Nov
- EY Technology Consulting (Manchester): about 28 Nov
- Thales (Cheadle): 6 Jan 2027

**Opening:**
- MI5: 19 Nov
- DE&S: about 23 Nov
- Bank of England: 7 Dec
- DWP Digital Manchester: about Feb 2027

## 6. Questions I'm unsure about
1. Should ghost or suspect jobs be dropped, or only ranked lower?
2. Is step 6 (alert emails covering Gradcracker, Salford, Civil Service Jobs and LinkedIn) worth building before step 4?
3. Should the main output stay Excel, or move to Telegram for action plus a Google Sheet as the record?
4. How much should I trust AI scoring over the rules, and how do I keep it honest?
