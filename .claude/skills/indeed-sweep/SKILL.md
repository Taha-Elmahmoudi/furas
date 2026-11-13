---
name: indeed-sweep
description: Use when the user asks to run the Indeed sweep, search Indeed for Furas, or get Indeed jobs into the Furas workbook. Searches Indeed through the official claude.ai Indeed connector, saves the jobs to Furas's inbox, then runs Furas so they are scored and merged with every other source.
---

# Indeed sweep

Furas cannot call Indeed itself: the official Indeed connector works only inside Claude and needs the
user's Indeed sign-in. So Claude does the Indeed part and hands the jobs to Furas through `inbox/`.

Only run this when the user asks in a live session. Never set it up to run unattended or on a
schedule: Indeed's connector is in beta and its terms don't clearly allow automated use.

## Steps

1. **Load the Indeed tools.** ToolSearch with query `indeed`. If nothing comes back, tell the user the
   connector isn't available in this session (it needs connecting in claude.ai Settings → Connectors,
   then a new session) and stop.
2. **Read the searches** from `profiles/taha.yaml` (`daily_searches`), or the profile the user names.
3. **Search Indeed:**
   - every daily search with location `Manchester`
   - the first six (the core cyber searches) again with location `United Kingdom`
   - Keep the job id, title, company, location, salary and link from each result.
   - Drop exact repeats (same id) between searches.
4. **Fetch details** (job detail tool) for up to 30 of the most relevant results. Pick titles that
   match the profile's role groups, are entry or graduate level, and are in Greater Manchester or
   remote. Details give the full description, which Furas needs for skills, clearance, years and
   visa checks. Don't fetch details for everything.
5. **Write** `inbox/indeed-YYYY-MM-DD.json` (today's date; add `-2`, `-3`… if the file exists) in
   exactly this format (only `title` is required; use null for anything unknown):
   ```json
   {
     "source": "Indeed",
     "created": "YYYY-MM-DD",
     "jobs": [
       {"source_id": "<Indeed job id>", "title": "...", "employer": "...", "location": "...",
        "salary_min": 30000, "salary_max": 34000, "posted": "YYYY-MM-DD", "closes": null,
        "description": "...", "apply_url": "https://...", "contract_type": "permanent", "remote": "hybrid"}
     ]
   }
   ```
   - Salaries are yearly numbers. Leave hourly or daily rates as the number given; Furas spots those.
   - Dates are ISO. Leave relative dates like "3 days ago" as null unless the tool gives a real date.
   - `remote` is `remote`, `hybrid` or `""`.
6. **Run Furas** from the project folder:
   ```
   eval "$(grep -E '^export (ADZUNA_APP_ID|ADZUNA_APP_KEY|REED_API_KEY|CH_API_KEY)=' ~/.zshrc)" && .venv/bin/python furas.py
   ```
   The workbook must be closed, or Furas saves `Furas Jobs (new).xlsx` instead.
7. **Report back**, briefly:
   - how many Indeed jobs were found
   - how many were already found by other sources: rows whose Source contains "Indeed + " or " + Indeed"
   - how many were Indeed-only
   - the best Indeed-only Strong or Good jobs, with title, employer, place, score and closing date

## Rules

- Use only the official claude.ai Indeed connector, never a third-party Indeed server or scraping.
- Don't use the connector's resume or profile tool unless the user asks for it.
- Never apply for jobs or contact employers on the user's behalf.
- If the connector errors or says "not connected", stop and tell the user. Don't retry in a loop.
