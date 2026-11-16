import zipfile
from datetime import date

from openpyxl import load_workbook

from models import Job
from sheet import write_workbook

TODAY = date(2026, 11, 15)
JOBS = [Job(source="Reed", source_id="1", title="SOC Analyst", employer="Acme Ltd", location="Manchester",
            apply_url="https://a", is_tech=True, score=60, band="Good")]

MARKET = [
    {"role": "SOC Analyst", "area": "North West England",
     "history": [("2026-05", 30000.0), ("2026-08", 32000.0), ("2026-10", 33500.0)],
     "histogram": [(20000, 13), (30000, 6), (40000, 17)],
     "top_companies": [("A", 5), ("B", 4), ("C", 3), ("D", 2), ("E", 1), ("F", 1)],
     "latest": 33500.0, "change_pct": 11.7},
    {"role": "IT Support", "area": "UK", "history": [("2026-09", 28000.0), ("2026-10", 27000.0)],
     "histogram": [], "top_companies": [], "latest": 27000.0, "change_pct": -3.6},
    {"role": "Pen Tester", "area": "UK", "history": [], "histogram": [], "top_companies": [],
     "latest": None, "change_pct": None},
]
INSIGHTS = {"days_covered": 5, "jobs": 120,
            "skills": [("SIEM", 40, 33.3), ("Python", 30, 25.0)],
            "certs": [("Security+", 12, 10.0)],
            "salary_by_group": [("SOC / blue team", 32000, 20, None, 0), ("IT / tech", 28000, 50, 27000, 12)],
            "graduate_salary": (26000, 9),
            "employers": [("Acme", 5, 2), ("Beta", 1, 3), ("Gamma", 2, 2)],
            "volume": [("2026-11-14", 30, 4)]}


def _write(tmp_path, run):
    path = tmp_path / "Furas Jobs.xlsx"
    write_workbook(path, JOBS, [], {"name": "Taha"}, {"today": TODAY, **run})
    return load_workbook(path)


def _charts(tmp_path):
    with zipfile.ZipFile(tmp_path / "Furas Jobs.xlsx") as z:
        return [z.read(n).decode() for n in z.namelist() if n.startswith("xl/charts/chart")]


def _find(ws, text):
    for row in ws.iter_rows():
        for c in row:
            if c.value == text:
                return c
    raise AssertionError(f"{text!r} not found")


def test_no_market_tab_without_data(tmp_path):
    wb = _write(tmp_path, {})
    assert "Market" not in wb.sheetnames
    wb = _write(tmp_path, {"market": [], "insights": {}})
    assert "Market" not in wb.sheetnames
    assert all(c.value != "Market" for c in wb["Read Me"]["A"])


def test_market_tab_layout(tmp_path):
    wb = _write(tmp_path, {"market": MARKET, "insights": INSIGHTS})
    names = wb.sheetnames
    assert names.index("Market") == names.index("Employers hiring") + 1
    assert names.index("My applications") == names.index("Market") + 1
    ws = wb["Market"]

    t = _find(ws, "Advertised salaries (Adzuna)")
    assert ws.cell(t.row + 1, 1).value.startswith("Average advertised salary from Adzuna")
    first = t.row + 3
    assert ws.cell(first, 1).value == "SOC Analyst" and ws.cell(first, 3).value == 33500
    assert ws.cell(first, 3).number_format == "£#,##0"
    assert abs(ws.cell(first, 4).value - 0.117) < 1e-9
    assert ws.cell(first, 4).font.color.rgb.endswith("00B050")
    assert ws.cell(first + 1, 4).font.color.rgb.endswith("C00000")
    assert ws.cell(first, 5).value == "£20k:13 · £30k:6 · £40k:17"
    assert ws.cell(first, 6).value == "A (5), B (4), C (3), D (2), E (1)"
    assert ws.cell(first + 2, 3).value is None and ws.cell(first + 2, 4).value is None

    t = _find(ws, "Salary trend by month")
    head = t.row + 2
    assert [ws.cell(head, c).value for c in range(1, 7)] == ["Role", "Area", "2026-05", "2026-08", "2026-09", "2026-10"]
    assert ws.cell(head + 1, 3).value == 30000 and ws.cell(head + 1, 5).value is None
    assert ws.cell(head + 2, 6).value == 27000
    charts = _charts(tmp_path)
    assert len(charts) == 1 and charts[0].count("<ser>") == 2

    t = _find(ws, "From Furas's own data (last 5 days)")
    assert ws.cell(t.row + 1, 1).value == "Based on 120 jobs over 5 days of Furas runs."
    assert ws.cell(t.row + 2, 1).value.startswith("Builds up over time")
    s = _find(ws, "Top skills asked")
    assert ws.cell(s.row + 2, 1).value == "SIEM" and ws.cell(s.row + 2, 2).value == 40
    s = _find(ws, "Salary by role type")
    assert ws.cell(s.row + 2, 2).value == 32000 and ws.cell(s.row + 2, 4).value is None
    assert ws.cell(s.row + 3, 4).value == 27000 and ws.cell(s.row + 3, 4).number_format == "£#,##0"
    g = _find(ws, "Graduate median salary")
    assert ws.cell(g.row, 2).value == 26000
    e = _find(ws, "Employers hiring more")
    assert [ws.cell(e.row + i, 4).value for i in (2, 3, 4)] == ["↑", "↓", "→"]
    assert "Market" in [c.value for c in wb["Read Me"]["A"]]


def test_market_tab_robust_to_empty_histories(tmp_path):
    market = [{"role": "SOC Analyst", "area": "UK", "history": [], "histogram": [], "top_companies": [],
               "latest": None, "change_pct": None}]
    wb = _write(tmp_path, {"market": market})
    ws = wb["Market"]
    assert not _charts(tmp_path)
    _find(ws, "Salary trend by month")
    wb = _write(tmp_path, {"insights": {"days_covered": 14, "jobs": 0, "graduate_salary": (None, 0)}})
    ws = wb["Market"]
    assert _find(ws, "Graduate median salary").offset(0, 1).value == "Not enough data yet"
    assert all(not str(c.value or "").startswith("Builds up") for row in ws.iter_rows() for c in row)
