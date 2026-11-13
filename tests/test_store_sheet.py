from datetime import date
from pathlib import Path

from openpyxl import load_workbook

from models import Job
from sheet import read_applications, write_workbook
from store import Store, dedupe

TODAY = date(2026, 11, 2)


def _job(src, sid, emp="Acme Ltd", title="SOC Analyst", loc="Manchester", url="https://a", smin=None, desc=""):
    return Job(source=src, source_id=sid, title=title, employer=emp, location=loc, apply_url=url,
               salary_min=smin, description=desc, is_tech=True, score=60, band="Good")


def test_dedupe_merges_two_sites():
    a = _job("Adzuna", "1", url="https://adzuna/1", smin=30000)
    b = _job("Reed", "2", emp="ACME LIMITED", url="https://reed/2", desc="full description here")
    out = dedupe([a, b])
    assert len(out) == 1
    j = out[0]
    assert j.salary_min == 30000 and j.description == "full description here"
    assert {j.apply_url, *j.other_links} == {"https://adzuna/1", "https://reed/2"}


def test_store_marks_new_once(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    j = dedupe([_job("Reed", "1")])
    st.upsert(j, TODAY)
    assert j[0].new and j[0].first_seen == TODAY
    j2 = dedupe([_job("Reed", "1")])
    st.upsert(j2, date(2026, 11, 3))
    assert not j2[0].new and j2[0].first_seen == TODAY


def test_applications_survive_rewrite(tmp_path):
    path = tmp_path / "Furas Jobs.xlsx"
    jobs = dedupe([_job("Reed", "1")])
    write_workbook(path, jobs, [], {"name": "Taha"}, {"today": TODAY})
    wb = load_workbook(path)
    ws = wb["My applications"]
    ws.append(["SOC Analyst", "Acme Ltd", "https://a", TODAY, "Applied", None, "sent CV"])
    wb.save(path)
    apps = read_applications(path)
    assert apps and apps[0][4] == "Applied"
    write_workbook(path, jobs, apps, {"name": "Taha"}, {"today": TODAY})
    assert read_applications(path) == apps


def test_locked_file_writes_new_copy(tmp_path, monkeypatch):
    path = tmp_path / "Furas Jobs.xlsx"
    import sheet
    real_save = sheet.Workbook.save

    def fake_save(self, p):
        if Path(p) == path:
            raise PermissionError("open in Excel")
        return real_save(self, p)
    monkeypatch.setattr(sheet.Workbook, "save", fake_save)
    written = write_workbook(path, dedupe([_job("Reed", "1")]), [], {"name": "Taha"}, {"today": TODAY})
    assert written.name == "Furas Jobs (new).xlsx" and written.exists()


def test_same_advert_in_many_towns_collapses_to_one_row():
    towns = ["Salford", "Bolton", "Stockport", "Leeds"]
    jobs = [_job("Reed", str(i), emp="ITOL Recruit", title="Trainee SOC Analyst", loc=t) for i, t in enumerate(towns)]
    jobs.append(_job("Reed", "9", emp="NCC Group", loc="Manchester"))
    out = dedupe(jobs)
    itol = [j for j in out if j.employer == "ITOL Recruit"]
    assert len(out) == 2 and len(itol) == 1
    assert itol[0].location.endswith("+3 other places")


def test_two_towns_stay_separate():
    out = dedupe([_job("Reed", "1", loc="Leeds"), _job("Reed", "2", loc="London")])
    assert len(out) == 2


def test_same_source_different_ids_stay_separate():
    """Two streams on one Workday site share a title; each keeps its own row and apply link."""
    tech = _job("Career page", "wd1", emp="Lloyds", title="Graduate Programme", url="https://lbg/tech")
    cyber = _job("Career page", "wd2", emp="Lloyds", title="Graduate Programme", url="https://lbg/cyber")
    out = dedupe([tech, cyber])
    assert len(out) == 2 and {j.apply_url for j in out} == {"https://lbg/tech", "https://lbg/cyber"}
    assert out[0].key == "lloyds|graduate programme|manchester" and out[1].key == "lloyds|graduate programme#2|manchester"
    assert len(dedupe([_job("Reed", "1"), _job("Reed", "1", url="https://b")])) == 1   # same id twice = one job


def test_cross_source_copies_still_merge():
    a, r = _job("Adzuna", "a1", url="https://adzuna/1"), _job("Reed", "r9", url="https://reed/9")
    i = _job("Indeed", "", url="https://indeed/x")
    out = dedupe([a, r, i])
    assert len(out) == 1 and out[0].source == "Adzuna + Reed + Indeed"
    assert {out[0].apply_url, *out[0].other_links} == {"https://adzuna/1", "https://reed/9", "https://indeed/x"}


def test_suffixed_sibling_is_not_collapsed_as_another_town():
    jobs = [_job("Career page", "wd1", emp="Lloyds", title="Graduate Programme", loc="Manchester"),
            _job("Career page", "wd2", emp="Lloyds", title="Graduate Programme", loc="Manchester"),
            _job("Career page", "wd3", emp="Lloyds", title="Graduate Programme", loc="London")]
    assert len(dedupe(jobs)) == 3


def test_career_page_link_wins_on_merge():
    reed = _job("Reed", "1", url="https://reed/1", smin=40000)
    cp = _job("Career page", "gh7", url="https://acme.com/jobs/7")
    [j] = dedupe([reed, cp])
    assert j.apply_url == "https://acme.com/jobs/7" and j.other_links == ["https://reed/1"] and j.salary_min == 40000
    [j] = dedupe([cp, _job("Adzuna", "2", url="https://adzuna/2")])    # career page first: nothing changes
    assert j.apply_url == "https://acme.com/jobs/7" and j.other_links == ["https://adzuna/2"]


def test_same_source_identical_wording_merges():
    from store import dedupe
    a = Job(source="Career page", source_id="r1", title="Analyst I, Falcon Complete", employer="CrowdStrike",
            location="Remote, GBR", description="Join the Falcon Complete team " * 20)
    b = Job(source="Career page", source_id="r2", title="Analyst I, Falcon Complete", employer="CrowdStrike",
            location="Remote, GBR", description="Join the Falcon Complete team " * 20)
    c = Job(source="Career page", source_id="r3", title="Analyst I, Falcon Complete", employer="CrowdStrike",
            location="Remote, GBR", description="A different stream: threat hunting focus " * 20)
    out = dedupe([a, b, c])
    assert len(out) == 2                                   # a + b merged, c (different wording) kept apart
    assert {j.source_id for j in out} == {"r1", "r3"}
