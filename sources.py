"""Job sources. Each one turns its own format into the shared Job record.
A source with no key, or one that fails, is skipped with a warning — the run carries on."""
from __future__ import annotations

import html
import logging
import os
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone
from urllib.parse import quote

from models import Job
from net import Net

log = logging.getLogger("furas")

ADZUNA_URL = "https://api.adzuna.com/v1/api/jobs/gb/search/{page}"
REED_SEARCH = "https://www.reed.co.uk/api/1.0/search"
REED_JOB = "https://www.reed.co.uk/api/1.0/jobs/{id}"
GREENHOUSE = "https://boards-api.greenhouse.io/v1/boards/{token}/jobs"
LEVER = "https://api.lever.co/v0/postings/{token}"
ASHBY = "https://api.ashbyhq.com/posting-api/job-board/{token}"
PINPOINT = "https://{token}.pinpointhq.com/postings.json"
SMARTRECRUITERS = "https://api.smartrecruiters.com/v1/companies/{token}/postings"
WORKABLE = "https://apply.workable.com/api/v1/widget/accounts/{token}"
WORKDAY = "https://{tenant}.{wd}.myworkdayjobs.com/wday/cxs/{tenant}/{site}"
NHS_SEARCH = "https://www.jobs.nhs.uk/api/v1/search_xml"
ORACLE_API = "https://{host}/hcmRestApi/resources/latest/"
WORKDAY_SEARCHES = ["cyber", "security", "SOC", "graduate", "IT support"]

# Search calls attempted per job board this run (one per page asked for; net.get_json may answer from its
# cache, so this is an upper bound on real HTTP requests). Adzuna's free tier allows roughly 250/day.
API_CALLS: dict[str, int] = {"adzuna": 0, "reed": 0}

UK_WORDS = re.compile(r"\b(uk|u\.k\.|united kingdom|great britain|england|scotland|wales|northern ireland|"
                      r"london|manchester|salford|birmingham|leeds|bristol|edinburgh|glasgow|cardiff|belfast|"
                      r"liverpool|sheffield|newcastle|nottingham|cambridge|oxford|reading|cheltenham|milton keynes|"
                      r"leicester|coventry|bath|brighton|southampton|(?<!new )york|gb)\b", re.I)


def is_uk_location(text: str) -> bool:
    return bool(UK_WORDS.search(text or ""))


def career_job_is_uk(job: Job, raw: dict) -> bool:
    """UK or UK-remote. Lever gives a country code, which wins when it is set."""
    country = (raw.get("country") or "").upper()
    if country:
        return country in ("GB", "UK") or is_uk_location(job.location)
    return is_uk_location(job.location) or (job.remote == "remote" and not job.location)


def _text(s) -> str:
    """HTML -> plain text."""
    s = html.unescape(str(s or ""))
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def _num(v):
    try:
        return float(v) if v not in (None, "", 0, "0") else None
    except (TypeError, ValueError):
        return None


def _iso_date(s) -> date | None:
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00")).date()
    except (TypeError, ValueError):
        return None


def _dmy(s) -> date | None:
    try:
        return datetime.strptime(str(s), "%d/%m/%Y").date()
    except (TypeError, ValueError):
        return None


REMOTE_PHRASES = re.compile(r"fully remote|100% remote|remote[- ]first|remote[- ]based|home[- ]based|work(ing)? from home|"
                            r"work(ing)? remotely|remote (working|role|position|job|basis|contract|opportunity)|"
                            r"(role|position|job) is remote|\(remote\)")
HYBRID_PHRASES = re.compile(r"hybrid (working|role|position|job|basis|model|pattern|arrangement)|hybrid[,:]? \d|"
                            r"\(hybrid\)|(role|position|job) is hybrid")


def _remote(*texts) -> str:
    """remote / hybrid / "". Short fields (title, location) count on the word alone; long text (a description) needs a
    working-pattern phrase, so "secure remote onboarding" or "hybrid cloud" don't make a job remote or hybrid."""
    short = " ".join(str(x) for x in texts if x and len(str(x)) <= 60).lower()
    long = " ".join(str(x) for x in texts if x and len(str(x)) > 60).lower()
    if re.search(r"\bremote\b", short) or REMOTE_PHRASES.search(f"{short} {long}"):
        return "remote"
    if re.search(r"\bhybrid\b", short) or HYBRID_PHRASES.search(f"{short} {long}"):
        return "hybrid"
    return ""


# ----------------------------------------------------------------- parsers
def parse_adzuna(it: dict) -> Job:
    loc = (it.get("location") or {}).get("display_name", "")
    return Job(source="Adzuna", source_id=str(it.get("id", "")), title=_text(it.get("title")),
               employer=(it.get("company") or {}).get("display_name", "") or "", location=loc,
               lat=_num(it.get("latitude")), lon=_num(it.get("longitude")),
               salary_min=_num(it.get("salary_min")), salary_max=_num(it.get("salary_max")),
               salary_estimated=str(it.get("salary_is_predicted", "0")) == "1",
               contract_type=it.get("contract_type") or "", contract_time=it.get("contract_time") or "",
               posted=_iso_date(it.get("created")), description=_text(it.get("description")),
               apply_url=it.get("redirect_url") or "", category=(it.get("category") or {}).get("label", ""),
               remote=_remote(it.get("title"), it.get("description"), loc),
               snippet_only=_text(it.get("description")).rstrip().endswith(("\u2026", "...")))


def parse_reed(it: dict) -> Job:
    return Job(source="Reed", source_id=str(it.get("jobId", "")), title=_text(it.get("jobTitle")),
               employer=it.get("employerName") or "", location=it.get("locationName") or "",
               salary_min=_num(it.get("minimumSalary")), salary_max=_num(it.get("maximumSalary")),
               posted=_dmy(it.get("date")), closes=_dmy(it.get("expirationDate")),
               description=_text(it.get("jobDescription")), apply_url=it.get("jobUrl") or "",
               remote=_remote(it.get("jobTitle"), it.get("locationName"), it.get("jobDescription")),
               snippet_only=True)                  # Reed search gives ~450 characters; reed_details fetches the rest


def parse_greenhouse(it: dict, employer: str) -> Job:
    loc = (it.get("location") or {}).get("name", "")
    return Job(source="Career page", source_id=f"gh{it.get('id')}", title=_text(it.get("title")),
               employer=employer, location=loc,
               posted=_iso_date(it.get("first_published") or it.get("updated_at")),
               closes=_iso_date(it.get("application_deadline")), description=_text(it.get("content")),
               apply_url=it.get("absolute_url") or "", remote=_remote(loc, it.get("title")))


def parse_lever(it: dict, employer: str) -> Job:
    cats = it.get("categories") or {}
    ms = it.get("createdAt")
    posted = datetime.fromtimestamp(ms / 1000, tz=timezone.utc).date() if isinstance(ms, (int, float)) else None
    sal = it.get("salaryRange") or {}
    return Job(source="Career page", source_id=f"lv{it.get('id')}", title=_text(it.get("text")),
               employer=employer, location=cats.get("location", "") or "",
               salary_min=_num(sal.get("min")), salary_max=_num(sal.get("max")),
               contract_time=(cats.get("commitment") or "").lower().replace("-", "_"), posted=posted,
               description=_text(it.get("descriptionPlain") or it.get("description")),
               apply_url=it.get("hostedUrl") or it.get("applyUrl") or "",
               remote=(it.get("workplaceType") or "").lower() if it.get("workplaceType") in ("remote", "hybrid")
               else _remote(cats.get("location")))


def parse_ashby(it: dict, employer: str) -> Job:
    wt = (it.get("workplaceType") or "").lower()
    return Job(source="Career page", source_id=f"ab{it.get('id')}", title=_text(it.get("title")),
               employer=employer, location=it.get("location") or "",
               contract_time="full_time" if it.get("employmentType") == "FullTime" else (it.get("employmentType") or ""),
               posted=_iso_date(it.get("publishedAt")),
               description=_text(it.get("descriptionPlain") or it.get("descriptionHtml")),
               apply_url=it.get("jobUrl") or it.get("applyUrl") or "",
               remote="remote" if wt == "remote" or (it.get("isRemote") and wt != "hybrid") else "hybrid" if wt == "hybrid" else "")


# The parsers below return (job, raw) where raw carries a two-letter "country" for career_job_is_uk.
def parse_pinpoint(it: dict, employer: str) -> tuple[Job, dict]:
    name = (it.get("location") or {}).get("name", "")          # e.g. "GBR Manchester Hardman Boulevard"
    code, _, place = name.partition(" ")
    vis = it.get("compensation_visible")
    desc = " ".join(_text(it.get(f)) for f in ("description", "key_responsibilities", "skills_knowledge_expertise"))
    j = Job(source="Career page", source_id=f"pp{it.get('id')}", title=_text(it.get("title")), employer=employer,
            location=place or name, salary_min=_num(it.get("compensation_minimum")) if vis else None,
            salary_max=_num(it.get("compensation_maximum")) if vis else None,
            contract_time=it.get("employment_type") or "", closes=_iso_date(it.get("deadline_at")),
            description=desc.strip(), apply_url=it.get("url") or "",
            remote=(it.get("workplace_type") or "").lower() if it.get("workplace_type") in ("remote", "hybrid") else "")
    return j, {"country": "GB" if code == "GBR" else code[:2] or "?"}


def parse_smartrecruiters(it: dict, employer: str) -> tuple[Job, dict]:
    loc = it.get("location") or {}
    company = (it.get("company") or {}).get("identifier", "")
    j = Job(source="Career page", source_id=f"sr{it.get('id')}", title=_text(it.get("name")), employer=employer,
            location=loc.get("city") or "", posted=_iso_date(it.get("releasedDate")),
            contract_time=((it.get("typeOfEmployment") or {}).get("label") or "").lower().replace("-", "_"),
            apply_url=f"https://jobs.smartrecruiters.com/{company}/{it.get('id')}",
            remote="remote" if loc.get("remote") else "hybrid" if loc.get("hybrid") else "")
    return j, {"country": (loc.get("country") or "?").upper()}


def parse_workable(it: dict, employer: str) -> tuple[Job, dict]:
    locs = it.get("locations") or [{}]
    j = Job(source="Career page", source_id=f"wk{it.get('shortcode')}", title=_text(it.get("title")), employer=employer,
            location=it.get("city") or locs[0].get("city") or "", posted=_iso_date(it.get("published_on")),
            contract_time=(it.get("employment_type") or "").lower().replace("-", "_"),
            apply_url=it.get("url") or "", remote="remote" if it.get("telecommuting") else "")
    code = locs[0].get("countryCode") or ("GB" if it.get("country") == "United Kingdom" else "?")
    return j, {"country": code}


def parse_workday(info: dict, employer: str) -> tuple[Job, dict]:
    """One Workday job detail (jobPostingInfo)."""
    places = [info.get("location") or "", *(info.get("additionalLocations") or [])]
    country = ((info.get("jobRequisitionLocation") or {}).get("country") or {}).get("alpha2Code") or "?"
    j = Job(source="Career page", source_id=f"wd{info.get('id')}", title=_text(info.get("title")), employer=employer,
            location=", ".join(p for p in places if p), posted=_iso_date(info.get("startDate")),
            closes=_iso_date(info.get("endDate")), contract_time=(info.get("timeType") or "").lower().replace(" ", "_"),
            description=_text(info.get("jobDescription")), apply_url=info.get("externalUrl") or "",
            remote=_remote(info.get("title"), info.get("location")))
    return j, {"country": country}


def oracle_list_url(host: str, site: str, keyword: str, limit: int = 25, offset: int = 0) -> str:
    """Oracle Recruiting Cloud job search. The finder's ; , = must stay literal, so the URL is built by hand."""
    finder = (f"findReqs;siteNumber={site},facetsList=LOCATIONS;TITLES;POSTING_DATES,keyword=\"{keyword}\","
              f"limit={limit},offset={offset},sortBy=POSTING_DATES_DESC")
    return (ORACLE_API.format(host=host) + "recruitingCEJobRequisitions?onlyData=true&expand=requisitionList"
            "&finder=" + quote(finder, safe=";,="))


def oracle_detail_url(host: str, site: str, job_id: str) -> str:
    return (ORACLE_API.format(host=host) + "recruitingCEJobRequisitionDetails?expand=all&onlyData=true&finder="
            + quote(f'ById;Id="{job_id}",siteNumber={site}', safe=";,="))


def parse_oracle(item: dict, detail: dict, host: str, site: str, employer: str) -> tuple[Job, dict]:
    """One Oracle job: the search result, plus its detail record when fetched (real town, closing date, pay)."""
    town = ((detail.get("workLocation") or [{}])[0] or {}).get("TownOrCity")
    pay_text = next((f.get("Value") or "" for f in detail.get("requisitionFlexFields") or []
                     if "salary" in (f.get("Prompt") or "").lower()), "")
    pay = [float(x) for x in re.findall(r"£\s*([\d,]+(?:\.\d+)?)", pay_text.replace(",", ""))]
    desc = detail.get("ExternalDescriptionStr") or item.get("ShortDescriptionStr")
    j = Job(source="Career page", source_id=f"or{item.get('Id')}", title=_text(item.get("Title")), employer=employer,
            location=town or (item.get("PrimaryLocation") or "").replace(", United Kingdom", ""),
            salary_min=pay[0] if pay else None, salary_max=pay[-1] if pay else None,
            posted=_iso_date(item.get("PostedDate")), closes=_iso_date((detail.get("ExternalPostedEndDate") or "")[:10]),
            description=_text(desc), apply_url=f"https://{host}/hcmUI/CandidateExperience/en/sites/{site}/job/{item.get('Id')}",
            remote=_remote(item.get("Title"), desc))
    return j, {"country": item.get("PrimaryLocationCountry") or "?"}


def parse_teamtailor(it: dict, employer: str) -> tuple[Job, dict]:
    """One item of a Teamtailor site's jobs.json (JSON Feed with a schema.org JobPosting inside)."""
    jp = it.get("_jobposting") or {}
    addr = ((jp.get("jobLocation") or [{}])[0] or {}).get("address") or {}
    jid = (jp.get("identifier") or {}).get("value") or it.get("id")
    j = Job(source="Career page", source_id=f"tt{jid}", title=_text(it.get("title")), employer=employer,
            location=addr.get("addressLocality") or "", posted=_iso_date(it.get("date_published")),
            contract_time=(jp.get("employmentType") or "").lower(), description=_text(it.get("content_html")),
            apply_url=it.get("url") or "", remote=_remote(it.get("title"), addr.get("addressLocality")))
    return j, {"country": addr.get("addressCountry") or "?"}


def parse_wordpress_job(it: dict, employer: str) -> tuple[Job, dict]:
    """One job from a WordPress jobs API (BAE Systems: /wp-json/wp/v2/jobs, details in the acf fields)."""
    acf = it.get("acf") or {}
    wt = (acf.get("workplace_type") or "").lower()
    j = Job(source="Career page", source_id=f"wp{acf.get('job_requisition_id') or it.get('id')}",
            title=_text(acf.get("job_title") or (it.get("title") or {}).get("rendered")), employer=employer,
            location=acf.get("location_from_ats") or acf.get("city_1") or "", posted=_iso_date(it.get("date")),
            description=_text(acf.get("job_description") or (it.get("content") or {}).get("rendered")),
            apply_url=it.get("link") or "", remote="remote" if "remote" in wt else "hybrid" if "hybrid" in wt else "")
    return j, {"country": acf.get("location_country_iso") or "?"}


def parse_nhs_xml(text: str) -> list[Job]:
    """NHS Jobs search_xml results."""
    try:
        root = ET.fromstring(text or "")
    except ET.ParseError:
        return []
    out = []
    for v in root.iter("vacancyDetails"):
        g = lambda tag: (v.findtext(tag) or "").strip()
        pay = [float(x) for x in re.findall(r"£\s*([\d,]+(?:\.\d+)?)", g("salary").replace(",", ""))]
        out.append(Job(source="NHS Jobs", source_id=g("id") or g("reference"), title=_text(g("title")),
                       employer=g("employer"), location="; ".join(l.text.strip() for l in v.iter("location") if l.text),
                       salary_min=pay[0] if pay else None, salary_max=pay[-1] if pay else None,
                       contract_type=g("type").lower(), posted=_iso_date(g("postDate")[:19]),
                       closes=_iso_date(g("closeDate")), description=_text(g("description")), apply_url=g("url"),
                       remote=_remote(g("title"), g("description"))))
    return out


# ----------------------------------------------------------------- fetchers
def nhs_search(net: Net, cfg: dict, keyword: str, location: str = "") -> list[Job]:
    n = cfg.get("nhs_jobs", {})
    if not n.get("enabled", True):
        return []
    out, want = [], int(n.get("results_per_search", 50))
    for page in range(1, max(1, want // 50) + 1):
        params = {"keyword": keyword, "limit": 50, "page": page}
        if location:
            params["location"] = location
        found = parse_nhs_xml(net.get_text(NHS_SEARCH, params) or "")
        out += found
        if len(found) < 50:
            break
    return out


def _workday(net: Net, cp: dict, emp: str) -> list[tuple[Job, dict]] | None:
    """Keyword searches on one Workday site, then each job's detail page (capped, cached for 3 days)."""
    base = WORKDAY.format(tenant=cp["tenant"], wd=cp.get("wd", "wd3"), site=cp["site"])
    paths, answered = [], False
    for q in cp.get("searches") or WORKDAY_SEARCHES:
        q = f"{q} {cp.get('search_suffix', '')}".strip()        # "United Kingdom" narrows global sites to UK jobs
        for offset in (0, 20, 40):
            body = net.post_json(f"{base}/jobs", {"appliedFacets": {}, "limit": 20, "offset": offset, "searchText": q})
            if body is None:
                break
            answered = True
            posts = body.get("jobPostings") or []
            paths += [p["externalPath"] for p in posts if p.get("externalPath")]
            if len(posts) < 20:
                break
    if not answered:
        return None
    out = []
    for path in list(dict.fromkeys(paths))[: int(cp.get("max_details", 40))]:
        d = net.get_json(f"{base}{path}", ttl_hours=72) or {}
        if d.get("jobPostingInfo"):
            out.append(parse_workday(d["jobPostingInfo"], emp))
    return out


def _oracle(net: Net, cp: dict, emp: str) -> list[tuple[Job, dict]] | None:
    """Keyword searches on one Oracle Recruiting Cloud site, then each job's detail record (capped, cached 3 days)."""
    host, site = cp["host"], cp["site"]
    items, answered = {}, False
    for q in cp.get("searches") or WORKDAY_SEARCHES:
        body = net.get_json(oracle_list_url(host, site, q, limit=50))
        if body is None:
            continue
        answered = True
        for it in ((body.get("items") or [{}])[0] or {}).get("requisitionList") or []:
            items.setdefault(it.get("Id"), it)
    if not answered:
        return None
    out = []
    for n, (jid, it) in enumerate(items.items()):
        d = net.get_json(oracle_detail_url(host, site, jid), ttl_hours=72) if n < int(cp.get("max_details", 30)) else None
        out.append(parse_oracle(it, ((d or {}).get("items") or [{}])[0] or {}, host, site, emp))
    return out


# ----------------------------------------------------------------- fetchers (job boards)
def adzuna_search(net: Net, cfg: dict, what: str, where: str = "", max_days: int | None = None) -> list[Job]:
    """Adzuna search, in pages of 50. Terms in adzuna.title_only_terms match the job title only."""
    app_id, key = os.environ.get("ADZUNA_APP_ID"), os.environ.get("ADZUNA_APP_KEY")
    a = cfg.get("adzuna", {})
    if not a.get("enabled", True) or not (app_id and key):
        return []
    out, want = [], int(a.get("results_per_search", 100))
    title_only = what.strip().lower() in {t.strip().lower() for t in a.get("title_only_terms") or []}
    for page in range(1, max(1, want // 50) + 1):
        params = {"app_id": app_id, "app_key": key, "title_only" if title_only else "what": what, "results_per_page": 50,
                  "max_days_old": max_days or a.get("max_days_old", 14), "sort_by": "date"}
        if where:
            params["where"] = where
        API_CALLS["adzuna"] += 1
        body = net.get_json(ADZUNA_URL.format(page=page), params)
        items = (body or {}).get("results") or []
        out += [parse_adzuna(i) for i in items]
        if len(items) < 50:
            break
    return out


def reed_search(net: Net, cfg: dict, keywords: str, location: str = "", graduate: bool = False) -> list[Job]:
    key = os.environ.get("REED_API_KEY")
    r = cfg.get("reed", {})
    if not r.get("enabled", True) or not key:
        return []
    out, want, skip = [], int(r.get("results_per_search", 100)), 0
    while skip < want:
        params = {"keywords": keywords, "resultsToTake": min(100, want - skip), "resultsToSkip": skip}
        if location:
            params["locationName"] = location
        if graduate:
            params["graduate"] = "true"
        API_CALLS["reed"] += 1
        body = net.get_json(REED_SEARCH, params, auth=(key, ""))
        items = (body or {}).get("results") or []
        out += [parse_reed(i) for i in items]
        if len(items) < params["resultsToTake"]:
            break
        skip += len(items)
    return out


def reed_details(net: Net, cfg: dict, jobs: list[Job]) -> None:
    """Full description, contract type and the employer's own apply link for Reed jobs, in the order given (put the
    relevant ones first). max_detail_calls caps NEW requests only: adverts already in the cache don't count."""
    key = os.environ.get("REED_API_KEY")
    if not key:
        return
    n, sent = int(cfg.get("reed", {}).get("max_detail_calls", 150)), 0
    for j in [j for j in jobs if j.source == "Reed"]:
        url = REED_JOB.format(id=j.source_id)
        cached = net.has(url, ttl_hours=72) if hasattr(net, "has") else False
        if not cached:
            if sent >= n:
                continue                           # stays snippet_only: scored with a "full advert not read" cap
            sent += 1
        d = net.get_json(url, auth=(key, ""), ttl_hours=72) or {}
        if d.get("jobDescription"):
            j.description = _text(d["jobDescription"])
            j.snippet_only = False
        ct = (d.get("contractType") or "").lower()
        j.contract_type = ct or j.contract_type
        j.contract_time = "full_time" if d.get("fullTime") else "part_time" if d.get("partTime") else j.contract_time
        if d.get("externalUrl"):
            j.other_links.append(j.apply_url)
            j.apply_url = d["externalUrl"]
        j.remote = j.remote or _remote(j.description)


def warn(warnings: list[str] | None, msg: str, *args) -> None:
    """Log a WARNING and keep it (if a list is given) so the run can show it in the workbook."""
    log.warning(msg, *args)
    if warnings is not None:
        warnings.append(msg % args)


def career_pages(net: Net, cfg: dict, warnings: list[str] | None = None) -> list[Job]:
    """Every configured employer page. A page that fails or comes back empty is reported (not just skipped):
    these endpoints are undocumented, so an employer quietly yielding 0 jobs usually means the site changed."""
    out = []
    for cp in cfg.get("career_pages") or []:
        t, token, emp = cp.get("type"), cp.get("token"), cp.get("employer", "")
        if t == "greenhouse":
            body = net.get_json(GREENHOUSE.format(token=token), {"content": "true"})
            pairs = [(parse_greenhouse(i, emp), i) for i in (body or {}).get("jobs") or []]
        elif t == "lever":
            body = net.get_json(LEVER.format(token=token), {"mode": "json"})
            pairs = [(parse_lever(i, emp), i) for i in (body if isinstance(body, list) else [])]
        elif t == "ashby":
            body = net.get_json(ASHBY.format(token=token), {"includeCompensation": "true"})
            pairs = [(parse_ashby(i, emp), i) for i in (body or {}).get("jobs") or []]
        elif t == "pinpoint":
            body = net.get_json(PINPOINT.format(token=token))
            pairs = [parse_pinpoint(i, emp) for i in (body or {}).get("data") or []]
        elif t == "smartrecruiters":
            body = net.get_json(SMARTRECRUITERS.format(token=token), {"limit": 100})
            pairs = [parse_smartrecruiters(i, emp) for i in (body or {}).get("content") or []]
        elif t == "workable":
            body = net.get_json(WORKABLE.format(token=token))
            pairs = [parse_workable(i, emp) for i in (body or {}).get("jobs") or []]
        elif t == "workday":
            found = _workday(net, cp, emp)
            body, pairs = found, found or []
        elif t == "oracle":
            found = _oracle(net, cp, emp)
            body, pairs = found, found or []
        elif t == "teamtailor":
            body = net.get_json(f"https://{cp['host']}/jobs.json")
            pairs = [parse_teamtailor(i, emp) for i in (body or {}).get("items") or []]
        elif t == "wordpress":
            seen, pairs, body = set(), [], None
            for flt in cp.get("filters") or [{}]:            # each filter is one API query, e.g. UK + cyber
                got = net.get_json(f"{cp['base']}/wp-json/wp/v2/jobs", {**flt, "per_page": 100})
                body = got if got is not None else body
                for i in got if isinstance(got, list) else []:
                    if i.get("id") not in seen:
                        seen.add(i.get("id"))
                        pairs.append(parse_wordpress_job(i, emp))
        else:
            body, pairs = None, []
        ident = token or cp.get("tenant") or cp.get("host") or cp.get("base") or "?"
        if body is None:
            warn(warnings, "Career page for %s (%s/%s) did not respond — skipped", emp, t, ident)
        elif not pairs:
            warn(warnings, "Career page for %s (%s/%s) returned 0 jobs — the site may have changed", emp, t, ident)
        for j, _ in pairs:
            j.cyber_employer = bool(cp.get("cyber"))
        out += [j for j, raw in pairs if career_job_is_uk(j, raw)]
    return out
