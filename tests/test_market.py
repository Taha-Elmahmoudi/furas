import logging

import market
from market import market_data, parse_histogram, parse_history, parse_top, trend

HISTORY = {"month": {"2026-10": 53196.33, "2025-11": 44998.32, "2026-04": 50000.0}}
HISTOGRAM = {"histogram": {"30000": 6, "20000": 13, "100000": 1}}
TOP = {"leaderboard": [{"canonical_name": "Bank of America", "count": 17},
                       {"canonical_name": "BAE Systems", "count": 21}]
       + [{"canonical_name": f"Co{i}", "count": i} for i in range(12)]}


def test_parse_history():
    assert parse_history(HISTORY) == [("2025-11", 44998.32), ("2026-04", 50000.0), ("2026-10", 53196.33)]
    assert parse_history({"month": {}}) == [] and parse_history(None) == [] and parse_history({}) == []


def test_parse_histogram():
    assert parse_histogram(HISTOGRAM) == [(20000, 13), (30000, 6), (100000, 1)]
    assert parse_histogram(None) == [] and parse_histogram({"histogram": {}}) == []


def test_parse_top():
    t = parse_top(TOP)
    assert len(t) == 10 and t[0] == ("BAE Systems", 21) and t[1] == ("Bank of America", 17)
    assert parse_top(None) == [] and parse_top({}) == []


def test_trend():
    assert trend([]) == (None, None)
    assert trend([("2026-10", 100.0)]) == (100.0, None)
    # 2026-04 is exactly 6 months before 2026-10 -> used as the base
    assert trend(parse_history(HISTORY)) == (53196.33, 6.4)
    # no month 6 back -> falls back to the earliest
    assert trend([("2026-01", 200.0), ("2026-03", 250.0)]) == (250.0, 25.0)
    # year boundary: 2026-02 minus 6 -> 2025-08
    assert trend([("2025-07", 1.0), ("2025-08", 100.0), ("2026-02", 90.0)]) == (90.0, -10.0)
    assert trend([("2026-01", 0.0), ("2026-02", 5.0)]) == (5.0, None)


class FakeNet:
    def __init__(self, fail=()):
        self.calls, self.fail = [], fail

    def get_json(self, url, params=None, ttl_hours=12):
        self.calls.append((url, dict(params or {}), ttl_hours))
        ep = url.rsplit("/", 1)[-1]
        if ep in self.fail:
            return None
        return {"history": HISTORY, "histogram": HISTOGRAM, "top_companies": TOP}[ep]


CFG = {"market": {"enabled": True, "roles": ["soc analyst", "data analyst"], "areas": ["UK", "North West England"],
                  "months": 12, "ttl_hours": 168}}


def _keys(monkeypatch):
    monkeypatch.setenv("ADZUNA_APP_ID", "id")
    monkeypatch.setenv("ADZUNA_APP_KEY", "key")


def test_market_data(monkeypatch, caplog):
    _keys(monkeypatch)
    net = FakeNet()
    with caplog.at_level(logging.INFO, logger="furas"):
        out = market_data(net, CFG)
    assert len(out) == 4 and len(net.calls) == 12
    r = out[1]
    assert set(r) == {"role", "area", "history", "histogram", "top_companies", "latest", "change_pct"}
    assert (r["role"], r["area"]) == ("soc analyst", "North West England")
    assert r["history"][0] == ("2025-11", 44998.32) and r["histogram"][0] == (20000, 13)
    assert len(r["top_companies"]) == 10 and r["latest"] == 53196.33 and r["change_pct"] == 6.4
    for url, p, ttl in net.calls:
        assert ttl == 168 and p["what"] in ("soc analyst", "data analyst") and p["location0"] == "UK"
        assert ("months" in p) == url.endswith("/history")
    uk = [p for _, p, _ in net.calls if p["what"] == "soc analyst"][:3]
    assert all("location1" not in p for p in uk)
    nw = [p for _, p, _ in net.calls if p.get("location1") == "North West England"]
    assert len(nw) == 6
    assert "4 of 4" in caplog.text


def test_market_data_partial_failure(monkeypatch):
    _keys(monkeypatch)
    out = market_data(FakeNet(fail=("histogram", "history")), CFG)
    r = out[0]
    assert r["history"] == [] and r["histogram"] == [] and r["latest"] is None and r["change_pct"] is None
    assert r["top_companies"][0] == ("BAE Systems", 21)


def test_market_data_disabled_or_no_keys(monkeypatch, caplog):
    monkeypatch.setattr(market, "_warned", False)
    _keys(monkeypatch)
    net = FakeNet()
    with caplog.at_level(logging.WARNING, logger="furas"):
        assert market_data(net, {"market": {**CFG["market"], "enabled": False}}) == []
        monkeypatch.delenv("ADZUNA_APP_KEY")
        assert market_data(net, CFG) == []
    assert net.calls == [] and caplog.text.count("market: skipped") == 1   # warned once
