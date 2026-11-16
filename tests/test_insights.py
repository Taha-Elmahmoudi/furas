import sqlite3
from datetime import date, timedelta

from insights import match_skills, snapshot, summarise
from models import Job
from store import Store

TODAY = date(2026, 11, 15)
SKILLS = ["python", "sql", "mitre att&ck", "scikit-learn", "iso 27001", "splunk"]


def _job(key, title="SOC Analyst", emp="Acme", group="SOC", smin=None, smax=None, desc="", tech=True, grad=False,
         gm=False, contract=False, certs=None):
    return Job(source="Reed", source_id=key, title=title, employer=emp, key=key, role_group=group, salary_min=smin,
               salary_max=smax, description=desc, is_tech=tech, is_graduate=grad, in_gm=gm, is_contract=contract,
               requirements={"certs": certs or [], "clearance": "", "years": None})


def test_skill_matching_whole_words():
    text = "Pythonic code, NoSQL stores, MITRE ATT&CK mapping, Scikit-Learn models and ISO  27001 audits"
    assert match_skills(text, SKILLS) == ["mitre att&ck", "scikit-learn", "iso 27001"]
    assert match_skills("Python, SQL and Splunk.", SKILLS) == ["python", "sql", "splunk"]


def test_snapshot_filters_and_is_idempotent(tmp_path):
    db = tmp_path / ".furas.sqlite"
    Store(db)                                           # shares the file with the jobs table
    jobs = [_job("a", desc="python"), _job("b", tech=False, grad=True), _job("c", tech=False)]
    assert snapshot(db, jobs, TODAY, SKILLS) == 2
    assert snapshot(db, jobs, TODAY, SKILLS) == 2
    con = sqlite3.connect(db)
    assert con.execute("SELECT COUNT(*) FROM job_snapshots").fetchone()[0] == 2
    assert con.execute("SELECT skills FROM job_snapshots WHERE key='a'").fetchone()[0] == '["python"]'
    assert con.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 0   # Store's table untouched


def test_summarise_maths(tmp_path):
    db = tmp_path / "s.sqlite"
    old = TODAY - timedelta(days=10)
    # day -10: two jobs seen only then (previous employer window), one later re-seen with a new salary
    snapshot(db, [_job("x", emp="Beta", smin=10000), _job("y", emp="Beta"), _job("s1", smin=99000)], old, SKILLS)
    jobs = [
        _job("s1", smin=30000, gm=True, desc="python splunk", certs=["CompTIA Security+"]),
        _job("s2", smin=31000, smax=33000, gm=True, desc="Python"),          # mid 32000
        _job("s3", smin=40100, gm=True, certs=["CompTIA Security+"]),
        _job("s4", smin=500, contract=True),                                   # contract: no salary
        _job("d1", group="Data", smin=25000, grad=True, emp="Gamma"),
        _job("d2", group="Data", smin=26000, grad=True, emp="Gamma"),          # Data n=2 -> dropped
        _job("g1", group="Dev", smin=15, grad=True, tech=False, emp="Gamma"),  # hourly 15 -> 29250
    ]
    snapshot(db, jobs, TODAY, SKILLS)
    snapshot(db, [_job("old", emp="Zeta")], TODAY - timedelta(days=40), SKILLS)  # outside the window
    s = summarise(db, TODAY)
    assert set(s) == {"days_covered", "jobs", "skills", "certs", "salary_by_group", "graduate_salary", "employers",
                      "volume"}
    assert s["days_covered"] == 2 and s["jobs"] == 9
    assert s["skills"] == [("python", 2, 22.2), ("splunk", 1, 11.1)]
    assert s["certs"] == [("CompTIA Security+", 2, 22.2)]
    # SOC: latest s1 is 30000 (not 99000), x=10000, s2=32000, s3=40100 -> median 31000; GM only s1,s2,s3 -> 32000
    assert s["salary_by_group"] == [("SOC", 31000, 4, 32000, 3)]
    assert s["graduate_salary"] == (26000, 3)                                  # 25000, 26000, 29250
    assert s["employers"] == [("Acme", 4, 1), ("Gamma", 3, 0)]   # s1 (Acme) was seen on day -10
    s14 = summarise(db, TODAY - timedelta(days=4))  # last 7 = days -10..-4, so the -10 snapshot counts as "last"
    assert s14["employers"] == [("Beta", 2, 0), ("Acme", 1, 0)]
    assert s["volume"] == [(old.isoformat(), 3, 0), (TODAY.isoformat(), 6, 3)]


def test_employer_previous_window(tmp_path):
    db = tmp_path / "s.sqlite"
    snapshot(db, [_job("a"), _job("b")], TODAY - timedelta(days=8), SKILLS)
    snapshot(db, [_job("a"), _job("c")], TODAY, SKILLS)
    assert summarise(db, TODAY)["employers"] == [("Acme", 2, 2)]


def test_empty_db(tmp_path):
    s = summarise(tmp_path / "e.sqlite", TODAY)
    assert s["jobs"] == 0 and s["skills"] == [] and s["graduate_salary"] == (None, 0) and s["volume"] == []
