"""UK job-market data from Adzuna (salary history, salary bands, top employers) for the Market tab.
Any call that fails is skipped — that field comes back empty and the run carries on."""
from __future__ import annotations

import logging
import os

from net import Net

log = logging.getLogger("furas")

ADZUNA_MARKET = "https://api.adzuna.com/v1/api/jobs/gb/{endpoint}"
_warned = False


# ----------------------------------------------------------------- parsers
def parse_history(body) -> list[tuple[str, float]]:
    """{"month": {"2026-10": 53196.33, ...}} -> [("YYYY-MM", value), ...] oldest first."""
    months = (body or {}).get("month") or {}
    out = []
    for m, v in months.items():
        try:
            out.append((str(m), float(v)))
        except (TypeError, ValueError):
            continue
    return sorted(out)


def parse_histogram(body) -> list[tuple[int, int]]:
    """{"histogram": {"20000": 13, ...}} -> [(band, count), ...] by band."""
    out = []
    for band, n in ((body or {}).get("histogram") or {}).items():
        try:
            out.append((int(float(band)), int(n)))
        except (TypeError, ValueError):
            continue
    return sorted(out)


def parse_top(body, limit: int = 10) -> list[tuple[str, int]]:
    """{"leaderboard": [{"canonical_name": ..., "count": ...}]} -> [(name, count), ...] up to limit."""
    rows = [(r.get("canonical_name") or r.get("display_name") or "", int(r.get("count") or 0))
            for r in (body or {}).get("leaderboard") or [] if isinstance(r, dict)]
    return sorted([r for r in rows if r[0]], key=lambda r: -r[1])[:limit]


def _back(month: str, n: int) -> str:
    y, m = map(int, month.split("-"))
    y, m = divmod(y * 12 + m - 1 - n, 12)
    return f"{y:04d}-{m + 1:02d}"


def trend(history: list[tuple[str, float]]) -> tuple[float | None, float | None]:
    """(latest value, % change vs 6 months earlier — or vs the earliest month if that one is missing)."""
    if not history:
        return None, None
    latest_m, latest = history[-1]
    vals = dict(history)
    base = vals.get(_back(latest_m, 6), history[0][1] if len(history) > 1 else None)
    change = round((latest - base) / base * 100, 1) if base else None
    return latest, change


# ----------------------------------------------------------------- fetch
def _location(area: str) -> dict:
    return {"location0": "UK"} if area.strip().upper() in ("UK", "") else {"location0": "UK", "location1": area}


def market_data(net: Net, cfg: dict) -> list[dict]:
    global _warned
    m = cfg.get("market", {}) or {}
    app_id, key = os.environ.get("ADZUNA_APP_ID"), os.environ.get("ADZUNA_APP_KEY")
    if not m.get("enabled", True) or not (app_id and key):
        if not _warned:
            log.warning("market: skipped (%s)", "disabled in config" if not m.get("enabled", True)
                        else "ADZUNA_APP_ID / ADZUNA_APP_KEY not set")
            _warned = True
        return []
    ttl, months = float(m.get("ttl_hours", 168)), int(m.get("months", 12))
    out, with_data = [], 0
    for role in m.get("roles") or []:
        for area in m.get("areas") or ["UK"]:
            base = {"app_id": app_id, "app_key": key, "what": role, **_location(area)}
            get = lambda ep, extra={}: net.get_json(ADZUNA_MARKET.format(endpoint=ep), {**base, **extra},
                                                    ttl_hours=ttl)
            history = parse_history(get("history", {"months": months}))
            histogram = parse_histogram(get("histogram"))
            top = parse_top(get("top_companies"))
            latest, change = trend(history)
            with_data += bool(history or histogram or top)
            out.append({"role": role, "area": area, "history": history, "histogram": histogram,
                        "top_companies": top, "latest": latest, "change_pct": change})
    log.info("market: %d of %d role/area pairs returned data", with_data, len(out))
    return out
