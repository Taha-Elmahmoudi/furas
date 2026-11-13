import json
from datetime import date
from pathlib import Path

from sources import parse_adzuna, parse_ashby, parse_greenhouse, parse_lever, parse_reed, is_uk_location

FIX = Path(__file__).parent / "fixtures"
load = lambda n: json.loads((FIX / n).read_text())


def test_parse_adzuna():
    j = parse_adzuna(load("adzuna.json"))
    assert j.title == "Graduate SOC Analyst"          # HTML tags removed
    assert j.employer == "Acme Cyber Ltd" and j.location.startswith("Manchester")
    assert (j.salary_min, j.salary_max, j.salary_estimated) == (30000, 34000, False)
    assert (j.lat, j.lon) == (53.4808, -2.2426)
    assert j.posted == date(2026, 11, 1) and j.contract_type == "permanent"
    assert j.apply_url.startswith("https://www.adzuna.co.uk/")


def test_parse_reed():
    j = parse_reed(load("reed.json"))
    assert j.posted == date(2026, 10, 28) and j.closes == date(2026, 11, 30)
    assert j.salary_min == 35000 and j.employer == "Northern Security Services"
    assert j.source_id == "51234567"


def test_parse_feeds():
    g = parse_greenhouse(load("greenhouse.json"), "Monzo")
    assert g.title and g.apply_url.startswith("http") and g.employer == "Monzo" and g.posted
    a = parse_ashby(load("ashby.json"), "Snyk")
    assert a.remote in ("remote", "hybrid") and a.posted and a.apply_url
    l = parse_lever(load("lever.json"), "Palantir")
    assert l.posted is not None and l.remote == "hybrid" and l.apply_url


def test_missing_fields_are_none():
    j = parse_adzuna({"id": "1", "title": "IT Support"})
    assert j.salary_min is None and j.posted is None and j.location == "" and j.employer == ""
    r = parse_reed({"jobId": 2, "jobTitle": "Receptionist"})
    assert r.closes is None and r.salary_max is None


def test_is_uk_location():
    assert is_uk_location("London, UK") and is_uk_location("Manchester") and is_uk_location("Remote - United Kingdom")
    assert not is_uk_location("Barcelona") and not is_uk_location("Singapore, Singapore")


def test_new_york_is_not_uk():
    assert not is_uk_location("New York, NY") and is_uk_location("York, North Yorkshire")


def test_lever_country_respected():
    from sources import parse_lever, career_job_is_uk
    us = {"id": "1", "text": "Analyst", "country": "US", "categories": {"location": "Remote"}, "workplaceType": "remote"}
    gb = {"id": "2", "text": "Analyst", "country": "GB", "categories": {"location": "London"}}
    assert not career_job_is_uk(parse_lever(us, "X"), us) and career_job_is_uk(parse_lever(gb, "X"), gb)
