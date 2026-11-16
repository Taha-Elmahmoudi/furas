"""Writes the Furas workbook. Your 'My applications' rows are read back and kept on every run."""
from __future__ import annotations

import logging
import urllib.parse
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.chart import LineChart, Reference, Series
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from models import Job

log = logging.getLogger("furas")
ARIAL, NAVY = "Arial", "1F3864"
H = Font(name=ARIAL, bold=True, color="FFFFFF", size=10)
HF = PatternFill("solid", fgColor=NAVY)
B = Font(name=ARIAL, size=10)
BB = Font(name=ARIAL, size=10, bold=True)
LINK = Font(name=ARIAL, size=10, color="0563C1", underline="single")
TITLE = Font(name=ARIAL, bold=True, size=12, color=NAVY)
INPUT = PatternFill("solid", fgColor="FFF2CC")
NOTE = Font(name=ARIAL, size=9, italic=True, color="808080")
SECTION = Font(name=ARIAL, bold=True, size=11, color=NAVY)
UP, DOWN = Font(name=ARIAL, size=10, color="00B050"), Font(name=ARIAL, size=10, color="C00000")
GBP, PCT = "£#,##0", "+0.0%;-0.0%;0.0%"
_t = Side(style="thin", color="D9D9D9")
BOX = Border(top=_t, bottom=_t, left=_t, right=_t)
CH = "https://find-and-update.company-information.service.gov.uk/company/"
APP_HEADERS = ["Job title", "Employer", "Apply link", "Date applied", "Status", "Follow-up date", "Notes"]
STATUSES = '"Applied,Interview,Offer,Rejected,No reply,Withdrawn"'

JOB_COLS = [  # header, width, value(job)
    ("Score", 7, lambda j: j.score), ("Fit", 9, lambda j: j.band), ("New?", 6, lambda j: "NEW" if j.new else ""),
    ("Job title", 36, lambda j: j.title), ("Employer", 26, lambda j: j.employer),
    ("Location", 22, lambda j: j.location), ("Km from home", 8, lambda j: j.distance_km),
    ("Greater Manchester?", 10, lambda j: "Yes" if j.in_gm else ""), ("Remote / hybrid", 9, lambda j: j.remote.title()),
    ("Salary", 18, lambda j: j.salary_text),
    ("Type", 14, lambda j: " ".join(x for x in (j.contract_type.title(), j.contract_time.replace("_", "-")) if x)),
    ("Posted", 11, lambda j: j.posted), ("Closes", 11, lambda j: j.closes),
    ("Certifications asked", 18, lambda j: ", ".join((j.requirements or {}).get("certs", []))),
    ("Clearance", 12, lambda j: (j.requirements or {}).get("clearance", "")),
    ("Years asked", 7, lambda j: (j.requirements or {}).get("years")),
    ("Right to work / visa", 16, lambda j: (j.requirements or {}).get("right_to_work", "")),
    ("Driving licence", 8, lambda j: "Yes" if (j.requirements or {}).get("driving") else ""),
    ("Why it fits", 40, lambda j: "; ".join(j.reasons)), ("Why it may not fit", 34, lambda j: "; ".join(j.misfit)),
    ("Worth relocating?", 10, lambda j: "Yes" if j.relocate else ""), ("Role type", 16, lambda j: j.role_group or ("Everyday" if j.is_everyday else "")),
    ("Apply", 8, lambda j: "Apply" if j.apply_url else ""), ("Other links", 30, lambda j: " ".join(j.other_links)),
    ("Company no.", 11, lambda j: j.company_number), ("Employer size", 14, lambda j: j.employer_size.title()),
    ("Agency?", 7, lambda j: "Yes" if j.is_agency else ""), ("Hiring contact", 12, lambda j: "Find"),
    ("Source", 16, lambda j: j.source),
]
IDX = {h: i for i, (h, _, _) in enumerate(JOB_COLS, 1)}


def _people_link(q: str) -> str:
    return "https://www.linkedin.com/search/results/people/?keywords=" + urllib.parse.quote(q)


def _hiring_query(j: Job) -> str:
    who = "hiring manager" if not j.is_tech else ("head of security" if j.role_group and j.role_group != "IT / tech"
                                                  else "IT manager")
    return f"{who} {j.employer}"


def _header(ws, row: int, headers: list[tuple[str, int]]):
    for c, (h, w) in enumerate(headers, 1):
        cell = ws.cell(row, c, h)
        cell.font, cell.fill, cell.border = H, HF, BOX
        cell.alignment = Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[get_column_letter(c)].width = w
    ws.row_dimensions[row].height = 30


def _jobs_tab(ws, title: str, jobs: list[Job], extra: list | None = None):
    ws["A1"] = title
    ws["A1"].font = TITLE
    cols = list(JOB_COLS) + (extra or [])
    _header(ws, 3, [(h, w) for h, w, _ in cols])
    for r, j in enumerate(jobs, 4):
        for c, (h, _, f) in enumerate(cols, 1):
            cell = ws.cell(r, c, f(j))
            cell.font, cell.border = B, BOX
            cell.alignment = Alignment(vertical="top", wrap_text=h in ("Job title", "Why it fits", "Why it may not fit"))
        for h in ("Posted", "Closes"):
            ws.cell(r, IDX[h]).number_format = "dd-mmm-yy"
        if j.apply_url:
            ws.cell(r, IDX["Apply"]).hyperlink, ws.cell(r, IDX["Apply"]).font = j.apply_url, LINK
        if j.company_number:
            c = ws.cell(r, IDX["Company no."])
            c.hyperlink, c.font = CH + j.company_number, LINK
        hc = ws.cell(r, IDX["Hiring contact"])
        if j.employer:
            hc.hyperlink, hc.font = _people_link(_hiring_query(j)), LINK
        else:
            hc.value = ""
    last = max(4, 3 + len(jobs))
    fit = get_column_letter(IDX["Fit"])
    for band, colour in (("Strong", "C6EFCE"), ("Good", "E2F0D9"), ("Stretch", "FFF2CC")):
        ws.conditional_formatting.add(f"{fit}4:{fit}{last}", CellIsRule(operator="equal", formula=[f'"{band}"'],
                                      fill=PatternFill("solid", fgColor=colour)))
    ws.freeze_panes = "E4"
    ws.auto_filter.ref = f"A3:{get_column_letter(len(cols))}{last}"


def _band(b) -> str:
    try:
        b = int(b)
    except (TypeError, ValueError):
        return str(b)
    return f"£{b // 1000}k" if b >= 1000 else f"£{b}"


def _cells(ws, row: int, values: list, fmt: dict | None = None):
    """Write one body row in the house style; fmt maps column -> number format."""
    for c, v in enumerate(values, 1):
        cell = ws.cell(row, c, v)
        cell.font, cell.border = B, BOX
        cell.alignment = Alignment(vertical="top", wrap_text=isinstance(v, str) and len(v) > 30)
        if fmt and c in fmt:
            cell.number_format = fmt[c]


def _section(ws, row: int, title: str, note: str = "") -> int:
    ws.cell(row, 1, title).font = SECTION
    if note:
        ws.cell(row + 1, 1, note).font = NOTE
        return row + 2
    return row + 1


def _small_header(ws, row: int, headers: list[str]):
    for c, h in enumerate(headers, 1):
        cell = ws.cell(row, c, h)
        cell.font, cell.fill, cell.border = H, HF, BOX
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    ws.row_dimensions[row].height = 30


def _itjw_range(lo, hi) -> str:
    if lo is None or hi is None:
        return ""
    return f"{_band(lo)}–{_band(hi)}"


def _itjw_section(ws, r: int, rows: list[dict]) -> int:
    """UK IT job market from IT Jobs Watch (CC BY-NC-SA 4.0, attribution required)."""
    for c in (7, 8, 9):
        ws.column_dimensions[get_column_letter(c)].width = 14
    r = _section(ws, r, "UK IT job market (IT Jobs Watch)",
                 "Permanent job adverts, last 6 months vs same period last year. "
                 "Source: IT Jobs Watch (itjobswatch.co.uk), CC BY-NC-SA 4.0.")
    _small_header(ws, r, ["Role / skill", "Area", "Demand rank", "Rank change", "Jobs (6 months)",
                          "Jobs last year", "Median salary (£)", "Median change %", "25th–75th range"])
    for d in rows:
        r += 1
        rc, mc = d.get("rank_change"), d.get("median_change_pct")
        _cells(ws, r, [d.get("term", ""), d.get("area", ""), d.get("rank"), rc, d.get("jobs"), d.get("jobs_prev"),
                       d.get("median"), None if mc is None else mc / 100, _itjw_range(d.get("p25"), d.get("p75"))],
               {4: "+0;-0;0", 7: GBP, 8: PCT})
        if rc:
            ws.cell(r, 4).font = UP if rc > 0 else DOWN
        if mc:
            ws.cell(r, 8).font = UP if mc > 0 else DOWN
    return r + 3


def _market_tab(ws, market: list[dict], insights: dict, itjw: list[dict] | None = None):
    ws["A1"] = "The job market: advertised salaries and what employers are asking for"
    ws["A1"].font = TITLE
    for c, w in enumerate((30, 24, 14, 14, 40, 50), 1):
        ws.column_dimensions[get_column_letter(c)].width = w
    r = 3
    if market:
        # 1. advertised salaries
        r = _section(ws, r, "Advertised salaries (Adzuna)",
                     "Average advertised salary from Adzuna, last 12 months. Adverts, not actual pay.")
        _small_header(ws, r, ["Role", "Area", "Average now", "Change vs 6 months ago", "Salary spread", "Top employers"])
        r += 1
        for m in market:
            ch = m.get("change_pct")
            spread = " · ".join(f"{_band(b)}:{n}" for b, n in (m.get("histogram") or []))
            tops = ", ".join(f"{name} ({n})" for name, n in (m.get("top_companies") or [])[:5])
            _cells(ws, r, [m.get("role", ""), m.get("area", ""), m.get("latest"),
                           None if ch is None else ch / 100, spread, tops], {3: GBP, 4: PCT})
            if ch is not None and ch != 0:
                ws.cell(r, 4).font = UP if ch > 0 else DOWN
            r += 1

        # 2. trend by month
        r = _section(ws, r + 1, "Salary trend by month",
                     "Average advertised salary per month, oldest on the left. Blank = no figure that month.")
        months = sorted({mo for m in market for mo, _ in (m.get("history") or [])})
        _small_header(ws, r, ["Role", "Area"] + months)
        for c in range(7, 3 + len(months)):
            ws.column_dimensions[get_column_letter(c)].width = 11
        head = r
        rows_with_history = []
        for m in market:
            r += 1
            hist = dict(m.get("history") or [])
            _cells(ws, r, [m.get("role", ""), m.get("area", "")] + [hist.get(mo) for mo in months],
                   {c: GBP for c in range(3, 3 + len(months))})
            if hist:
                rows_with_history.append((r, m))
        if months and rows_with_history:
            nw = [x for x in rows_with_history if x[1].get("area") == "North West England"]
            pick = (nw + [x for x in rows_with_history if x not in nw])[:4]
            chart = LineChart()
            chart.title, chart.y_axis.title, chart.x_axis.title = "Average advertised salary", "£", "Month"
            chart.y_axis.numFmt = GBP
            chart.height, chart.width = 7.5, 16
            last_col = 2 + len(months)
            for row, m in pick:
                s = Series(Reference(ws, min_col=3, max_col=last_col, min_row=row), title=f"{m.get('role', '')}, {m.get('area', '')}")
                chart.series.append(s)
            chart.set_categories(Reference(ws, min_col=3, max_col=last_col, min_row=head))
            ws.add_chart(chart, f"{get_column_letter(last_col + 2)}{head}")
            r = max(r, head + 15)
        r += 2

    if itjw:
        r = _itjw_section(ws, r, itjw)

    if insights:
        # 3. Furas's own data
        days = int(insights.get("days_covered") or 0)
        r = _section(ws, r, f"From Furas's own data (last {days} days)",
                     f"Based on {insights.get('jobs', 0)} jobs over {days} days of Furas runs.")
        if days < 7:
            ws.cell(r, 1, "Builds up over time: more reliable after a couple of weeks of daily runs.").font = NOTE
            r += 1
        r += 1
        for title, key, label in (("Top skills asked", "skills", "Skill"), ("Top certifications", "certs", "Certification")):
            ws.cell(r, 1, title).font = BB
            r += 1
            _small_header(ws, r, [label, "Jobs", "% of jobs"])
            for name, n, share in insights.get(key) or []:
                r += 1
                _cells(ws, r, [name, n, None if share is None else share / 100], {3: "0%"})
            r += 2
        ws.cell(r, 1, "Salary by role type").font = BB
        r += 1
        _small_header(ws, r, ["Role type", "Median UK", "Jobs", "Median Greater Manchester", "Jobs"])
        for grp, med, n, med_gm, n_gm in insights.get("salary_by_group") or []:
            r += 1
            _cells(ws, r, [grp, med, n, med_gm, n_gm], {2: GBP, 4: GBP})
        r += 2
        med, n = (list(insights.get("graduate_salary") or ()) + [None, 0])[:2]
        ws.cell(r, 1, "Graduate median salary").font = BB
        c = ws.cell(r, 2, med if med is not None else "Not enough data yet")
        c.font = B
        if med is not None:
            c.number_format = GBP
        ws.cell(r, 3, f"from {n or 0} graduate jobs").font = NOTE
        r += 2
        ws.cell(r, 1, "Employers hiring more").font = BB
        r += 1
        _small_header(ws, r, ["Employer", "Last 7 days", "Previous 7 days", "Trend"])
        for name, last7, prev7 in insights.get("employers") or []:
            r += 1
            a, b = last7 or 0, prev7 or 0
            _cells(ws, r, [name, last7, prev7, "↑" if a > b else "↓" if a < b else "→"])
            ws.cell(r, 4).font = UP if a > b else DOWN if a < b else B
    ws.freeze_panes = "A2"


def read_applications(path: Path) -> list[list]:
    """Rows Taha typed into 'My applications' (kept exactly as they are)."""
    try:
        wb = load_workbook(path)
    except (FileNotFoundError, OSError, KeyError, ValueError):
        return []
    if "My applications" not in wb.sheetnames:
        return []
    rows = []
    for row in wb["My applications"].iter_rows(min_row=2, max_col=len(APP_HEADERS), values_only=True):
        if any(v not in (None, "") for v in row):
            rows.append(list(row))
    return rows


def write_workbook(path: Path, jobs: list[Job], applications: list[list], profile: dict, run: dict) -> Path:
    today = run.get("today") or date.today()
    applied = {(str(a[0]).lower(), str(a[1]).lower()) for a in applications if a and a[0]}
    ranked = sorted(jobs, key=lambda j: (-j.score, j.title))
    wb = Workbook()
    ws = wb.active
    ws.title = "New today"
    _jobs_tab(ws, f"New since the last run ({today:%d %b %Y}): best first", [j for j in ranked if j.new])
    _jobs_tab(wb.create_sheet("All open jobs"), "Every job found: nothing hidden, best fit first", ranked,
              extra=[("Applied?", 8, lambda j: "Yes" if (j.title.lower(), j.employer.lower()) in applied else "")])
    grads = sorted([j for j in jobs if j.is_graduate], key=lambda j: (j.closes or date(2100, 1, 1), -j.score))
    _jobs_tab(wb.create_sheet("Graduate schemes"), "Graduate, entry-level and early-careers roles: closing soonest first",
              grads, extra=[("Days left", 8, lambda j: (j.closes - today).days if j.closes else None)])

    # employers hiring
    emp = wb.create_sheet("Employers hiring")
    emp["A1"] = "Employers with tech roles open: best targets for direct outreach"
    emp["A1"].font = TITLE
    groups: dict[str, list[Job]] = defaultdict(list)
    for j in jobs:
        if j.is_tech and j.employer:
            groups[j.employer].append(j)
    _header(emp, 3, [("Employer", 30), ("Tech roles open", 9), ("Best score", 8), ("Roles", 50), ("Locations", 30),
                     ("Company no.", 11), ("Employer size", 14), ("Agency?", 7), ("Find hiring manager", 14),
                     ("Find recruiter", 12)])
    rows = sorted(groups.items(), key=lambda kv: (-len(kv[1]), -max(j.score for j in kv[1])))
    for r, (name, js) in enumerate(rows, 4):
        best = max(js, key=lambda j: j.score)
        vals = [name, len(js), best.score, "; ".join(dict.fromkeys(j.title for j in js))[:500],
                "; ".join(dict.fromkeys(j.location for j in js if j.location))[:200], best.company_number,
                best.employer_size.title(), "Yes" if best.is_agency else "", "LinkedIn", "LinkedIn"]
        for c, v in enumerate(vals, 1):
            cell = emp.cell(r, c, v)
            cell.font, cell.border = B, BOX
            cell.alignment = Alignment(vertical="top", wrap_text=c in (4, 5))
        emp.cell(r, 9).hyperlink, emp.cell(r, 9).font = _people_link(_hiring_query(best)), LINK
        emp.cell(r, 10).hyperlink, emp.cell(r, 10).font = _people_link(f"talent acquisition {name}"), LINK
        if best.company_number:
            emp.cell(r, 6).hyperlink, emp.cell(r, 6).font = CH + best.company_number, LINK
    emp.freeze_panes = "B4"

    # market (only when the run brought market data)
    market, insights = run.get("market") or [], run.get("insights") or {}
    itjw = run.get("itjobswatch") or []
    if market or insights or itjw:
        _market_tab(wb.create_sheet("Market"), market, insights, itjw)

    # my applications (Taha's own rows, kept)
    ap = wb.create_sheet("My applications")
    _header(ap, 1, [(h, w) for h, w in zip(APP_HEADERS, (36, 26, 30, 12, 12, 12, 40))])
    for r, row in enumerate(applications, 2):
        for c, v in enumerate(row, 1):
            cell = ap.cell(r, c, v)
            cell.font = B
            if isinstance(v, (date, datetime)):
                cell.number_format = "dd-mmm-yy"
    for r in range(2, max(len(applications) + 2, 200)):
        for c in (4, 5, 6, 7):
            ap.cell(r, c).fill = INPUT
    dv = DataValidation(type="list", formula1=STATUSES, allow_blank=True)
    ap.add_data_validation(dv)
    dv.add("E2:E1000")
    ap.freeze_panes = "A2"

    # read me
    rm = wb.create_sheet("Read Me")
    rm.column_dimensions["A"].width, rm.column_dimensions["B"].width = 24, 100
    lines = [("Furas: job search", None),
             ("Profile", profile.get("name", "")), ("Run", f"{run.get('started', datetime.now()):%d %b %Y %H:%M}"),
             ("Searches", ", ".join(run.get("searches", []))), ("Sources", run.get("sources", "")),
             ("Jobs found", str(len(jobs))), ("", None), ("How to read it", None),
             ("Score / Fit", "0-100. Strong 60+, Good 45-59, Stretch 30-44, Low under 30. Every job is listed; "
                             "'Why it may not fit' explains a low score."),
             ("Requirements", "Certifications, clearance, years, right to work and driving licence, taken from the "
                              "job text. Information only: nothing is filtered out."),
             ("Worth relocating?", "Outside Greater Manchester, not remote, and high pay / well-known employer / graduate role."),
             ("Hiring contact", "Opens a LinkedIn search for the likely hiring manager (log in first). "
                                "Verified emails come in Phase 2."),
             ("My applications", "Yellow cells are yours: add a row per application. Furas keeps them every run."),
             ("Tip", "Salaries marked (estimate) are Adzuna's guess, not the employer's figure.")]
    if market or insights:
        lines += [("Market", "Advertised salaries from Adzuna (average now, change vs 6 months ago, spread, top "
                             "employers) and a month-by-month trend chart. Adverts, not actual pay."),
                  ("Market: Furas data", "Skills, certifications, salaries by role type and employers hiring more, "
                                         "counted from Furas's own daily runs. Gets more reliable over time.")]
    if itjw:
        lines += [("Market: IT Jobs Watch", "UK IT job demand rank, advert counts and median salaries per role / "
                                            "skill, last 6 months vs a year ago. Source: IT Jobs Watch "
                                            "(itjobswatch.co.uk), CC BY-NC-SA 4.0, personal non-commercial use.")]
    for i, (a, b) in enumerate(lines, 1):
        rm.cell(i, 1, a).font = Font(name=ARIAL, size=14 if i == 1 else 10, bold=b is None or i == 1,
                                     color=NAVY if b is None else "000000")
        if b is not None:
            c = rm.cell(i, 2, b)
            c.font, c.alignment = B, Alignment(wrap_text=True, vertical="top")

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        wb.save(path)
        return path
    except (PermissionError, OSError):
        alt = path.with_name(f"{path.stem} (new){path.suffix}")
        wb.save(alt)
        log.warning("%s is open (probably in Excel), so this run was saved as %s", path.name, alt.name)
        return alt
