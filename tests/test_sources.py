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


# ----------------------------------------------------------------- job-board paging, title_only, call counting
class FakeNet:
    """Answers each get_json with `sizes` results in turn (empty after that) and records the params sent."""
    def __init__(self, sizes, key="results"):
        self.sizes, self.key, self.calls = list(sizes), key, []

    def get_json(self, url, params=None, auth=None, ttl_hours=12):
        self.calls.append((url, dict(params or {})))
        n = self.sizes.pop(0) if self.sizes else 0
        return {self.key: [{"id": str(i), "jobId": i, "title": "T", "jobTitle": "T"} for i in range(n)]}


def _keys(monkeypatch):
    for k in ("ADZUNA_APP_ID", "ADZUNA_APP_KEY", "REED_API_KEY"):
        monkeypatch.setenv(k, "x")


def test_adzuna_paginates_to_250(monkeypatch):
    from sources import adzuna_search
    _keys(monkeypatch)
    net = FakeNet([50] * 10)
    jobs = adzuna_search(net, {"adzuna": {"results_per_search": 250}}, "soc analyst")
    assert len(jobs) == 250 and len(net.calls) == 5
    assert [u.rsplit("/", 1)[1] for u, _ in net.calls] == ["1", "2", "3", "4", "5"]


def test_adzuna_stops_on_short_page(monkeypatch):
    from sources import adzuna_search
    _keys(monkeypatch)
    net = FakeNet([50, 21])
    assert len(adzuna_search(net, {"adzuna": {"results_per_search": 250}}, "soc analyst")) == 71
    assert len(net.calls) == 2


def test_reed_paginates_to_250(monkeypatch):
    from sources import reed_search
    _keys(monkeypatch)
    net = FakeNet([100, 100, 50])
    jobs = reed_search(net, {"reed": {"results_per_search": 250}}, "soc analyst")
    assert len(jobs) == 250
    assert [(p["resultsToTake"], p["resultsToSkip"]) for _, p in net.calls] == [(100, 0), (100, 100), (50, 200)]


def test_reed_stops_on_short_page(monkeypatch):
    from sources import reed_search
    _keys(monkeypatch)
    net = FakeNet([100, 30])
    assert len(reed_search(net, {"reed": {"results_per_search": 250}}, "soc analyst")) == 130
    assert len(net.calls) == 2


def test_adzuna_title_only_terms(monkeypatch):
    from sources import adzuna_search
    _keys(monkeypatch)
    cfg = {"adzuna": {"results_per_search": 50, "title_only_terms": ["cloud security"]}}
    net = FakeNet([1])
    adzuna_search(net, cfg, "Cloud Security")
    p = net.calls[0][1]
    assert p["title_only"] == "Cloud Security" and "what" not in p
    net = FakeNet([1])
    adzuna_search(net, cfg, "soc analyst")
    p = net.calls[0][1]
    assert p["what"] == "soc analyst" and "title_only" not in p


def test_api_calls_counted(monkeypatch):
    import sources
    _keys(monkeypatch)
    monkeypatch.setattr(sources, "API_CALLS", {"adzuna": 0, "reed": 0})
    sources.adzuna_search(FakeNet([50, 10]), {"adzuna": {"results_per_search": 250}}, "soc")
    sources.reed_search(FakeNet([100, 100, 50]), {"reed": {"results_per_search": 250}}, "soc")
    assert sources.API_CALLS == {"adzuna": 2, "reed": 3}
