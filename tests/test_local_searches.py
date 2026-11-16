from argparse import Namespace
from pathlib import Path

import pytest

import furas
from models import load_profile

ROOT = Path(__file__).resolve().parent.parent


MINE = ROOT / "profiles" / "taha.yaml"          # personal, gitignored: absent on a fresh checkout


def _args(role=None, where=None):
    return Namespace(role=role, where=where, profile="profiles/example.yaml", no_alerts=True, verbose=False)


def _profile(**extra):
    p = load_profile(ROOT / "profiles" / "example.yaml")
    p.pop("local_search_where", None)
    p.update(extra)
    return p


def test_daily_terms_searched_uk_wide_and_near_manchester():
    p = _profile(local_search_where="Manchester")
    plan = furas.search_plan(p, _args())
    terms = p["daily_searches"]
    assert plan == [pair for q in terms for pair in ((q, ""), (q, "Manchester"))]


def test_without_setting_only_uk_wide():
    p = _profile()
    plan = furas.search_plan(p, _args())
    assert plan == [(q, "") for q in p["daily_searches"]]
    assert furas.search_plan(_profile(local_search_where=""), _args()) == plan


def test_role_run_has_no_local_pass():
    p = _profile(local_search_where="Manchester")
    assert furas.search_plan(p, _args(role="SOC analyst")) == [("SOC analyst", "")]
    assert furas.search_plan(p, _args(role="SOC analyst", where="Leeds")) == [("SOC analyst", "Leeds")]
    assert furas.search_plan(p, _args(role="receptionist")) == [("receptionist", "Oldham")]


def test_daily_run_with_where_has_no_local_pass():
    p = _profile(local_search_where="Manchester")
    assert furas.search_plan(p, _args(where="Leeds")) == [(q, "Leeds") for q in p["daily_searches"]]


@pytest.mark.skipif(not MINE.exists(), reason="personal profile not present")
def test_profile_has_local_setting_and_new_titles():
    p = load_profile(MINE)
    assert p["local_search_where"] == "Manchester"
    for t in ["cyber security engineer", "service desk analyst", "1st line support", "vulnerability analyst",
              "SOC analyst", "graduate cyber security"]:
        assert t in p["daily_searches"]


def test_run_fetches_each_plan_entry(monkeypatch):
    """run() calls every fetcher once per (term, where) from search_plan."""
    calls = []

    def fake(name):
        def f(net, cfg, q, where):
            calls.append((name, q, where))
            return []
        return f

    monkeypatch.setattr(furas, "search_plan", lambda profile, args: [("SOC analyst", ""), ("SOC analyst", "Manchester")])
    for n in ("adzuna_search", "reed_search", "nhs_search"):
        monkeypatch.setattr(furas, n, fake(n))

    class Stop(Exception):
        pass

    def stop(*a, **k):
        raise Stop
    monkeypatch.setattr(furas, "career_pages", stop)   # halt run() right after the search loop
    monkeypatch.setattr(furas, "Net", lambda *a, **k: None)
    try:
        furas.run(_args())
    except Stop:
        pass
    assert sorted(calls) == sorted((n, "SOC analyst", w) for n in ("adzuna_search", "reed_search", "nhs_search")
                                   for w in ("", "Manchester"))
