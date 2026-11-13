from pathlib import Path

from models import Job, job_key, load_config, load_profile

ROOT = Path(__file__).resolve().parent.parent


def test_job_key_dedupes():
    a = Job(source="adzuna", source_id="1", title="SOC Analyst", employer="Acme Ltd",
            location="Manchester, Greater Manchester")
    b = Job(source="reed", source_id="9", title="SOC analyst", employer="ACME LIMITED", location="Manchester")
    c = Job(source="reed", source_id="10", title="SOC analyst", employer="ACME LIMITED", location="Leeds")
    assert job_key(a) == job_key(b)
    assert job_key(a) != job_key(c)


def test_config_and_profile_load():
    cfg = load_config(ROOT / "config.yaml")
    prof = load_profile(ROOT / "profiles" / "example.yaml")
    assert cfg["reed"]["max_detail_calls"] == 300
    assert prof["home"]["town"] == "Oldham"
    assert "threat intelligence" in [k for g in prof["role_groups"].values() for k in g]


def test_salary_text_day_and_hour_rates():
    from models import Job
    assert Job(source="x", source_id="1", title="t", salary_min=400, salary_max=450).salary_text == "£400–£450/day"
    assert Job(source="x", source_id="2", title="t", salary_min=92.11, salary_max=92.11).salary_text == "£92.11/hr"
    assert Job(source="x", source_id="3", title="t", salary_min=30000, salary_max=35000).salary_text == "£30k–£35k"
