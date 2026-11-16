from datetime import date
from pathlib import Path

from openpyxl import load_workbook

from itjobswatch import itjobswatch_data, itjw_url, parse_summary
from models import Job
from sheet import write_workbook

FIX = Path(__file__).parent / "fixtures"
UK = (FIX / "itjobswatch_soc_uk.html").read_text(encoding="utf-8")
NW = (FIX / "itjobswatch_soc_nw.html").read_text(encoding="utf-8")


def test_parse_uk_fixture():
    d = parse_summary(UK)
    assert d["period"] == "14 Nov 2026"
    assert (d["rank"], d["rank_change"], d["jobs"], d["jobs_prev"], d["salaries_quoted"]) == (698, -82, 147, 48, 99)
    assert (d["p10"], d["p25"], d["median"], d["p75"], d["p90"]) == (40000, 45000, 55000, 65000, 72000)
    assert d["median_change_pct"] == 28.83
    assert d["median_prev"] == 42692


def test_parse_nw_fixture_and_junk():
    # the saved NW page is a "location could not be found" page: no summary table -> None, no crash
    assert parse_summary(NW) is None
    assert parse_summary("") is None
    assert parse_summary(None) is None
    assert parse_summary("<table class='summary'><tr><td>x</td></tr>") is None


def test_partial_table():
    html = ("<table class='summary'><tr><th></th><th>6 months to<br>1 Jan 2026</th></tr>"
            "<tr><td>Rank</td><td>12</td></tr><tr><td>Median annual salary (50<sup>th</sup> Percentile)</td>"
            "<td>&#163;1,234</td></tr></table>")
    d = parse_summary(html)
    assert d["period"] == "1 Jan 2026" and d["rank"] == 12 and d["median"] == 1234
    assert d["jobs"] is None and d["median_prev"] is None and d["median_change_pct"] is None


class FakeNet:
    def __init__(self, pages):
        self.pages, self.calls = pages, []

    def get_text(self, url, params=None, ttl_hours=12):
        self.calls.append((url, ttl_hours))
        return self.pages.get(url)


def test_url_building():
    assert itjw_url("SOC Analyst", "uk") == "https://www.itjobswatch.co.uk/jobs/uk/SOC%20Analyst.do"
    assert itjw_url("SOC Analyst", "north-west") == "https://www.itjobswatch.co.uk/jobs/north%20west/SOC%20Analyst.do"


def test_itjobswatch_data():
    net = FakeNet({itjw_url("SOC Analyst", "uk"): UK, itjw_url("SOC Analyst", "north-west"): NW})
    cfg = {"itjobswatch": {"enabled": True, "terms": ["SOC Analyst", "Python"], "areas": ["uk", "north-west"],
                           "ttl_hours": 168}}
    out = itjobswatch_data(net, cfg)
    assert len(net.calls) == 4 and all(t == 168 for _, t in net.calls)
    assert len(out) == 1
    assert out[0]["term"] == "SOC Analyst" and out[0]["area"] == "UK" and out[0]["median"] == 55000


def test_disabled():
    net = FakeNet({})
    assert itjobswatch_data(net, {"itjobswatch": {"enabled": False, "terms": ["x"]}}) == []
    assert itjobswatch_data(net, {}) == []
    assert net.calls == []


def test_sheet_section_only_itjobswatch(tmp_path):
    row = {"term": "SOC Analyst", "area": "UK", **parse_summary(UK)}
    path = tmp_path / "Furas Jobs.xlsx"
    jobs = [Job(source="Reed", source_id="1", title="SOC Analyst", employer="Acme", location="Manchester",
                apply_url="https://a", is_tech=True, score=60, band="Good")]
    write_workbook(path, jobs, [], {"name": "Taha"}, {"today": date(2026, 11, 15), "itjobswatch": [row]})
    wb = load_workbook(path)
    assert "Market" in wb.sheetnames
    ws = wb["Market"]
    vals = [c.value for r in ws.iter_rows() for c in r if c.value is not None]
    assert "UK IT job market (IT Jobs Watch)" in vals
    assert any(isinstance(v, str) and "Source: IT Jobs Watch" in v and "CC BY-NC-SA 4.0" in v for v in vals)
    for r in ws.iter_rows():
        if r[0].value == "SOC Analyst":
            cells = r
            break
    assert [c.value for c in cells[:7]] == ["SOC Analyst", "UK", 698, -82, 147, 48, 55000]
    assert abs(cells[7].value - 0.2883) < 1e-9 and cells[8].value == "£45k–£65k"
    assert cells[3].font.color.rgb.endswith("C00000") and cells[7].font.color.rgb.endswith("00B050")
    rm = [c.value for c in wb["Read Me"]["B"] if c.value]
    assert any("Source: IT Jobs Watch" in v for v in rm)


def test_skill_page_job_count():
    from pathlib import Path
    from itjobswatch import parse_summary
    d = parse_summary((Path(__file__).parent / "fixtures" / "itjobswatch_python_uk.html").read_text(encoding="utf-8"))
    assert d["jobs"] == 6442 and d["jobs_prev"] == 4432 and d["rank"] == 28
