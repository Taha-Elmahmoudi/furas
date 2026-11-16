"""UK IT job stats per role / skill from IT Jobs Watch (itjobswatch.co.uk) for the Market tab.
Content is CC BY-NC-SA 4.0: personal, non-commercial use with attribution "Source: IT Jobs Watch".
Read politely: one cached GET per term x area page, no retries beyond net.py's own, nothing else fetched."""
from __future__ import annotations

import logging
import re
import urllib.parse
from html.parser import HTMLParser

log = logging.getLogger("furas")

ITJW_URL = "https://www.itjobswatch.co.uk/jobs/{area}/{term}.do"
AREA_LABELS = {"uk": "UK", "north west": "North West"}


class _FirstSummary(HTMLParser):
    """Collects the rows (lists of cell texts) of the first <table class="summary">."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.state = "before"          # before -> in -> done
        self.depth = 0
        self.rows: list[list[str]] = []
        self.cell: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        if self.state == "done":
            return
        if tag == "table":
            if self.state == "before" and "summary" in (dict(attrs).get("class") or "").split():
                self.state, self.depth = "in", 1
            elif self.state == "in":
                self.depth += 1
        elif self.state == "in":
            if tag == "tr":
                self.rows.append([])
            elif tag in ("td", "th"):
                self.cell = []
            elif tag == "br" and self.cell is not None:
                self.cell.append(" ")

    def handle_endtag(self, tag):
        if self.state != "in":
            return
        if tag in ("td", "th") and self.cell is not None:
            if self.rows:
                self.rows[-1].append(re.sub(r"\s+", " ", "".join(self.cell)).strip())
            self.cell = None
        elif tag == "table":
            self.depth -= 1
            if self.depth == 0:
                self.state = "done"

    def handle_data(self, data):
        if self.state == "in" and self.cell is not None:
            self.cell.append(data)


def _num(text: str | None) -> float | None:
    """'£55,000' -> 55000.0, '+28.83%' -> 28.83, '-82' -> -82.0; None if no number."""
    if not text:
        return None
    m = re.search(r"[-+−]?\d[\d,]*(?:\.\d+)?", text)
    if not m:
        return None
    try:
        return float(m.group().replace(",", "").replace("−", "-"))
    except ValueError:
        return None


def _int(text: str | None) -> int | None:
    v = _num(text)
    return None if v is None else int(round(v))


def parse_summary(html: str | None) -> dict | None:
    """The term's stats from the first summary table, or None if the page has no such table."""
    if not html:
        return None
    p = _FirstSummary()
    try:
        p.feed(html)
        p.close()
    except Exception as e:          # a malformed page must never break a run
        log.debug("itjobswatch: parse error %s", e)
        return None
    if not p.rows:
        return None
    head, body = p.rows[0], p.rows[1:]
    period = re.sub(r"^6 months to\s*", "", head[1]).strip() if len(head) > 1 else ""

    def row(match) -> list[str]:
        for r in body:
            if r and match(r[0].lower()):
                return r[1:]
        return []

    def cell(match, i: int = 0) -> str | None:
        r = row(match)
        return r[i] if len(r) > i else None

    is_jobs = lambda s: s.startswith("permanent") and (s.endswith("jobs") or " jobs citing " in s)   # roles / skills
    is_median = lambda s: s.startswith("median annual salary")
    out = {
        "period": period,
        "rank": _int(cell(lambda s: s == "rank")),
        "rank_change": _int(cell(lambda s: s.startswith("rank change"))),
        "jobs": _int(cell(is_jobs)),
        "jobs_prev": _int(cell(is_jobs, 1)),
        "salaries_quoted": _int(cell(lambda s: s.startswith("number of salaries"))),
        "p10": _int(cell(lambda s: s.startswith("10th percentile"))),
        "p25": _int(cell(lambda s: s.startswith("25th percentile"))),
        "median": _int(cell(is_median)),
        "median_change_pct": _num(cell(lambda s: s.startswith("median % change"))),
        "median_prev": _int(cell(is_median, 1)),
        "p75": _int(cell(lambda s: s.startswith("75th percentile"))),
        "p90": _int(cell(lambda s: s.startswith("90th percentile"))),
    }
    if all(v is None for k, v in out.items() if k != "period"):
        return None
    return out


def _area_slug(area: str) -> str:
    """'north-west' -> 'north west' (the site's own links use spaces; 'north-west' is 'not found')."""
    return re.sub(r"\s+", " ", str(area).replace("-", " ")).strip().lower()


def itjw_url(term: str, area: str) -> str:
    q = lambda s: urllib.parse.quote(s, safe="")
    return ITJW_URL.format(area=q(_area_slug(area)), term=q(str(term).strip()))


def area_label(area: str) -> str:
    slug = _area_slug(area)
    return AREA_LABELS.get(slug, slug.title())


def itjobswatch_data(net, cfg: dict) -> list[dict]:
    c = cfg.get("itjobswatch") or {}
    if not c.get("enabled", False):
        return []
    ttl = float(c.get("ttl_hours", 168))
    terms, areas = c.get("terms") or [], c.get("areas") or ["uk"]
    out, pages = [], 0
    for term in terms:
        for area in areas:
            pages += 1
            parsed = parse_summary(net.get_text(itjw_url(term, area), ttl_hours=ttl))
            if parsed:
                out.append({"term": term, "area": area_label(area), **parsed})
    log.info("itjobswatch: %d of %d term/area pages returned stats", len(out), pages)
    return out
