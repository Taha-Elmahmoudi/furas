import json
from datetime import date

from importer import archive, read_inbox


def _write(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_valid_json(tmp_path):
    _write(tmp_path / "indeed.json", {"source": "Indeed", "created": "2026-11-09", "jobs": [{
        "source_id": "abc123", "title": "Graduate SOC Analyst", "employer": "Acme Ltd", "location": "Manchester",
        "salary_min": 30000, "salary_max": 34000, "posted": "2026-11-08", "closes": "2026-11-30",
        "description": "<p>Monitor <b>alerts</b></p>", "apply_url": "https://example.com/1",
        "contract_type": "permanent", "remote": "Hybrid working"}]})
    jobs, files = read_inbox(tmp_path)
    assert files == [tmp_path / "indeed.json"] and len(jobs) == 1
    j = jobs[0]
    assert (j.source, j.source_id, j.title, j.employer, j.location) == (
        "Indeed", "abc123", "Graduate SOC Analyst", "Acme Ltd", "Manchester")
    assert (j.salary_min, j.salary_max) == (30000, 34000)
    assert j.posted == date(2026, 11, 8) and j.closes == date(2026, 11, 30)
    assert j.description == "Monitor alerts"
    assert j.apply_url == "https://example.com/1" and j.contract_type == "permanent"
    assert j.remote == "hybrid"


def test_json_title_only(tmp_path):
    _write(tmp_path / "a.json", {"jobs": [{"title": "Junior Pen Tester", "posted": "not a date", "remote": None},
                                          {"employer": "No Title Ltd"}]})
    jobs, _ = read_inbox(tmp_path)
    assert len(jobs) == 1
    j = jobs[0]
    assert j.source == "Import" and j.title == "Junior Pen Tester"
    assert j.source_id and j.posted is None and j.remote == "" and j.employer == ""
    again, _ = read_inbox(tmp_path)
    assert again[0].source_id == j.source_id          # stable id


def test_malformed_json_skipped(tmp_path, caplog):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    _write(tmp_path / "wrong.json", {"jobs": "nope"})
    _write(tmp_path / "good.json", {"jobs": [{"title": "SOC Analyst"}]})
    jobs, files = read_inbox(tmp_path)
    assert [j.title for j in jobs] == ["SOC Analyst"]
    assert files == [tmp_path / "good.json"]
    assert "bad.json" in caplog.text
    archive(files, tmp_path)
    assert bad.exists() and (tmp_path / "wrong.json").exists()


def test_csv_flexible_headers(tmp_path):
    (tmp_path / "my list.csv").write_text(
        "Job Title,Company,Location,Salary,Deadline,URL,Description\n"
        'SOC Analyst,Acme Ltd,Salford,"£30,000 - £34,000",30/11/2026,https://x.com/1,<p>Nice</p>\n'
        "Cyber Graduate,Beta plc,Leeds,£30k,2026-12-01,https://x.com/2,\n"
        ",Gamma Ltd,Bolton,,,,\n", encoding="utf-8")
    jobs, files = read_inbox(tmp_path)
    assert len(files) == 1 and len(jobs) == 2
    a, b = jobs
    assert a.source == "Import (my list.csv)" and a.employer == "Acme Ltd" and a.location == "Salford"
    assert (a.salary_min, a.salary_max) == (30000, 34000) and a.closes == date(2026, 11, 30)
    assert a.apply_url == "https://x.com/1" and a.description == "Nice"
    assert (b.salary_min, b.salary_max) == (30000, 30000) and b.closes == date(2026, 12, 1)
    assert a.source_id and a.source_id != b.source_id


def test_archive_no_overwrite(tmp_path):
    done = tmp_path / "done"
    f = _write(tmp_path / "jobs.json", {"jobs": [{"title": "A"}]})
    archive([f], tmp_path)
    assert not f.exists() and (done / "jobs.json").exists()
    f = _write(tmp_path / "jobs.json", {"jobs": [{"title": "B"}]})
    archive([f], tmp_path)
    assert json.loads((done / "jobs.json").read_text())["jobs"][0]["title"] == "A"
    assert json.loads((done / "jobs-1.json").read_text())["jobs"][0]["title"] == "B"


def test_ignores_other_files_and_subfolders(tmp_path):
    (tmp_path / "notes.txt").write_text("hello")
    (tmp_path / "README.txt").write_text("formats")
    sub = tmp_path / "done"
    sub.mkdir()
    _write(sub / "old.json", {"jobs": [{"title": "Old"}]})
    _write(tmp_path / "new.json", {"jobs": [{"title": "New"}]})
    jobs, files = read_inbox(tmp_path)
    assert [j.title for j in jobs] == ["New"] and files == [tmp_path / "new.json"]


def test_missing_folder(tmp_path):
    assert read_inbox(tmp_path / "nope") == ([], [])
