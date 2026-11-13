Drop job lists here. Each daily run (furas.py with no --role) reads every .json and .csv file in
this folder, adds the jobs to the workbook, then moves the file into done/.

JSON: {"source": "Indeed", "jobs": [{"title": "...", "employer": "...", "location": "...",
       "salary_min": 30000, "salary_max": 34000, "posted": "2026-11-08", "closes": "2026-11-30",
       "description": "...", "apply_url": "https://...", "contract_type": "permanent", "remote": "hybrid"}]}
      Only "title" is required.
CSV:  a header row with: title (or job title), employer (or company), location, salary (e.g. "£30k"),
      closing date (or closes / deadline, YYYY-MM-DD or DD/MM/YYYY), link (or url), description.

A file that cannot be read is skipped with a warning and stays here.
