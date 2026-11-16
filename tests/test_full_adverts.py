"""Reed full adverts go to the relevant jobs first, cached adverts don't use up the daily limit, Reed jobs still on a
search snippet are flagged, and off-target NHS Jobs results are dropped before the slow steps (2026-11-16)."""
from pathlib import Path

import furas
from enrich import classify
from models import Job, load_profile
from net import Net
from sources import parse_reed, reed_details

PROF = load_profile(Path(__file__).resolve().parent.parent / "profiles" / "example.yaml")


class DetailNet:
    """Reed detail answers; ids in `cached` count as already in the cache."""
    def __init__(self, cached=()):
        self.cached, self.fetched = set(cached), []

    def has(self, url, params=None, ttl_hours=12):
        return url.rstrip("/").rsplit("/", 1)[1] in self.cached

    def get_json(self, url, params=None, auth=None, ttl_hours=12):
        jid = url.rstrip("/").rsplit("/", 1)[1]
        if jid not in self.cached:
            self.fetched.append(jid)
        return {"jobDescription": f"Full advert for {jid}. 2 to 3 years experience."}


def _reed(i, title="SOC Analyst"):
    return parse_reed({"jobId": i, "jobTitle": title, "employerName": "Acme", "locationName": "Leeds",
                       "jobDescription": "Short search snippet..."})


def test_reed_search_result_is_snippet_only():
    assert _reed(1).snippet_only


def test_full_advert_clears_snippet_only(monkeypatch):
    monkeypatch.setenv("REED_API_KEY", "x")
    j = _reed(1)
    reed_details(DetailNet(), {"reed": {"max_detail_calls": 5}}, [j])
    assert not j.snippet_only and "2 to 3 years" in j.description


def test_cached_adverts_do_not_use_up_the_limit(monkeypatch):
    monkeypatch.setenv("REED_API_KEY", "x")
    jobs = [_reed(i) for i in range(1, 6)]
    net = DetailNet(cached={"1", "2", "3"})
    reed_details(net, {"reed": {"max_detail_calls": 2}}, jobs)
    assert net.fetched == ["4", "5"]                     # 3 from cache + 2 new calls
    assert not any(j.snippet_only for j in jobs)


def test_over_the_limit_stays_snippet_only(monkeypatch):
    monkeypatch.setenv("REED_API_KEY", "x")
    jobs = [_reed(i) for i in range(1, 4)]
    reed_details(DetailNet(), {"reed": {"max_detail_calls": 2}}, jobs)
    assert [j.snippet_only for j in jobs] == [False, False, True]


def test_relevant_reed_jobs_get_full_adverts_first():
    jobs = [_reed(1, "Care Assistant"), _reed(2, "Warehouse Operative"), _reed(3, "Graduate SOC Analyst"),
            _reed(4, "Cyber Security Analyst")]
    order = furas.reed_detail_order(jobs, PROF)
    assert [j.source_id for j in order[:2]] == ["3", "4"]


def test_net_has_reports_cache(tmp_path):
    net = Net(tmp_path / "c.sqlite")
    url = "https://example.invalid/x"
    assert not net.has(url)
    net.db.execute("INSERT INTO http VALUES (?,?,strftime('%s','now'))", (net._key("GET", url, None, None, True), "{}"))
    assert net.has(url) and not net.has(url, ttl_hours=0)


def test_off_target_nhs_jobs_dropped():
    nhs = lambda t: Job(source="NHS Jobs", source_id=t, title=t, employer="NHS Trust")
    jobs = [nhs("Staff Nurse"), nhs("Cyber Security Analyst"), nhs("Graduate Management Trainee"),
            Job(source="Reed", source_id="r", title="Staff Nurse")]
    kept, dropped = furas.drop_off_target_nhs(jobs, PROF)
    assert [j.source_id for j in kept] == ["Cyber Security Analyst", "Graduate Management Trainee", "r"]
    assert dropped == 1
