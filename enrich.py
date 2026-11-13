"""Adds facts to each job: what kind of role it is, distance from home, hard requirements,
and Companies House facts about the employer."""
from __future__ import annotations

import logging
import math
import os
import re
from datetime import date

from models import Job
from net import Net

log = logging.getLogger("furas")
MANCHESTER = (53.4808, -2.2426)
PHYSICAL_SECURITY = re.compile(r"\b(guard|door supervisor|patrol|cctv|sia|security officer|security operative|"
                               r"retail security|static security|mobile security|key holder)\b", re.I)
DIGITAL = re.compile(r"\b(cyber|information|it|network|data|cloud|soc|application|digital|computer)\b", re.I)
CLINICAL = re.compile(r"psychiatr|psycholog|nurs(e|ing)|clinical|mental health|therap|medical|doctor|social work|"
                      r"midwi|patholog|paramedic", re.I)       # NHS "forensic" roles that aren't digital
NON_TECH = re.compile(r"\b(sales|marketing|business development|account (executive|manager)|finance|legal|counsel|hr|people|"
                      r"recruit\w*|talent|office|payroll|procurement|communications|events?|partner\w*)\b", re.I)
AGENCY = re.compile(r"\b(recruit\w*|staffing|resourcing|personnel|talent|search and selection|hays|reed|adecco|"
                    r"randstad|manpower|michael page|robert half|harvey nash|search consultancy)\b", re.I)
AGENCY_SIC = {"78109", "78200", "78300"}
CONTRACT = re.compile(r"(?<!term )\b(contract|contractor|outside ir35|inside ir35|day rate|per day|p/d)\b", re.I)
TRAINING_AD = re.compile(r"\b(training course|course)\b", re.I)
TRAINING_DESC = re.compile(r"course fees?|job guarantee|guaranteed (a )?job|study programme", re.I)

CERTS = {  # label: pattern
    "Security+": r"security\s*\+|security plus|sec\+", "Network+": r"network\s*\+", "CompTIA A+": r"\ba\+",
    "CySA+": r"cysa\+?", "PenTest+": r"pentest\+", "CISSP": r"\bcissp\b", "CISM": r"\bcism\b", "CISA": r"\bcisa\b",
    "CEH": r"\bceh\b|certified ethical hacker", "OSCP": r"\boscp\b", "CREST": r"\bcrest\b",
    "GIAC": r"\bgiac\b|\bgcih\b|\bgcia\b|\bgcfa\b|\bgsec\b", "SSCP": r"\bsscp\b", "ISO 27001 LI/LA": r"27001 (lead )?(implementer|auditor)",
    "Azure (AZ/SC)": r"\b(az|sc)-\d{3}\b", "AWS certification": r"aws certified", "CCNA": r"\bccna\b",
    "ITIL": r"\bitil\b", "BTL1": r"\bbtl1\b|blue team level", "eJPT": r"\bejpt\b",
}


def is_agency_name(name: str) -> bool:
    return bool(AGENCY.search(name or ""))


def extract_requirements(text: str) -> dict:
    t = text or ""
    low = t.lower()
    certs = [label for label, pat in CERTS.items() if re.search(pat, low)]
    clearance = ""
    if re.search(r"\be?DV\b", t) or "developed vetting" in low:
        clearance = "DV"
    elif re.search(r"\bSC\b|security check(ed)? clearance|\bsc clear", t):
        clearance = "SC"
    elif re.search(r"\bnppv\d?\b", low):
        clearance = "NPPV"
    elif re.search(r"\bbpss\b|baseline personnel", low):
        clearance = "BPSS"
    elif "security clearance" in low:
        clearance = "Clearance (level not stated)"
    yrs = [int(n) for n in re.findall(r"(\d{1,2})\s*\+?\s*(?:years|yrs)", low) if int(n) <= 20]
    rtw = ""
    if re.search(r"(no|not able to|unable to|cannot|can't|do not|don't) (offer |provide )?(visa )?sponsor", low):
        rtw = "no sponsorship"
    elif re.search(r"visa sponsorship (is )?(available|offered)|we (can|will) sponsor", low):
        rtw = "sponsorship available"
    elif "right to work" in low:
        rtw = "right to work required"
    students_only = bool(re.search(r"penultimate year|currently (studying|enrolled)|current (undergraduate|student)s? only|"
                                   r"return(ing)? to (university|your studies)", low))
    # clearance you can get ("eligible to obtain") is fine; clearance you must ALREADY hold is a disqualifier
    can_obtain = bool(re.search(r"eligib(le|ility) (to obtain |to gain |to undergo |for )|willing(ness)? to (undergo|obtain|go through)|"
                                r"ability to (obtain|gain|achieve)|(will be|is) required to (obtain|undergo)|able to (obtain|gain|achieve)|"
                                r"must be able to (pass|achieve)|subject to (obtaining|achieving)", low))
    clearance_held = bool(clearance) and not can_obtain and bool(re.search(
        r"(currently|already) hold|hold(s|ing)? (a |an )?(current|active|existing|valid|live)|"
        r"(active|existing|current|live|valid) (e?dv|sc|ctc|nppv\d?|bpss|security|developed vetting)(\s|-)|"
        r"must (already )?hold (a |an )?(current |active |valid )?(e?dv|sc|ctc|nppv|bpss|security)", low))
    uk_nationality = bool(re.search(r"british (citizen|national|passport)|\buk nationals?\b|uk nationality|"
                                    r"resided in the uk for|\d+ years'? (of )?(uk|continuous|continuous uk) residen", low))
    return {"certs": certs, "clearance": clearance, "years": max(yrs) if yrs else None, "students_only": students_only,
            "degree": bool(re.search(r"\b(degree|bsc|msc|ba |2:1|2\.1)\b", low)),
            "right_to_work": rtw, "driving": bool(re.search(r"driving licen[cs]e", low)),
            "clearance_held": clearance_held, "uk_nationality": uk_nationality}


def _has(text: str, word: str) -> bool:
    return re.search(rf"(?<![a-z]){re.escape(word.lower())}(?![a-z])", text.lower()) is not None


def classify(job: Job, profile: dict) -> None:
    title = job.title or ""
    clinical = CLINICAL.search(title) or (job.source == "NHS Jobs" and CLINICAL.search(job.employer or ""))
    physical = bool(PHYSICAL_SECURITY.search(title) or clinical) and not DIGITAL.search(title)
    job.role_group = "" if physical else next(
        (g for g, words in (profile.get("role_groups") or {}).items() if any(_has(title, w) for w in words)), "")
    if not job.role_group and job.cyber_employer and not NON_TECH.search(title):
        job.role_group = "Cyber (general)"
    job.is_tech = bool(job.role_group) or (job.category == "IT Jobs" and not physical)
    head = f"{title} {(job.description or '')[:300]}"
    job.is_graduate = any(_has(title, w) for w in profile.get("entry_words", [])) or _has(head, "graduate scheme") \
        or _has(head, "graduate programme")
    job.is_everyday = not job.is_tech and any(_has(title, w) for w in profile.get("everyday_roles", []))
    if not job.remote and _has(job.location, "remote"):
        job.remote = "remote"
    job.requirements = extract_requirements(f"{title} {job.description}")
    job.is_agency = is_agency_name(job.employer)
    fixed_term = re.search(r"fixed[- ]term", title, re.I)
    job.is_contract = not fixed_term and ((job.contract_type or "").lower() == "contract" or bool(CONTRACT.search(title)))
    job.is_training_ad = job.is_training_ad or bool(TRAINING_AD.search(title)) \
        or bool(TRAINING_DESC.search(job.description or ""))


def mark_training_providers(jobs: list[Job], cfg: dict) -> None:
    """Employers in config.yaml's training_providers advertise paid courses as jobs."""
    names = [n for n in cfg.get("training_providers") or []]
    for j in jobs:
        if any(_has(j.employer, n) for n in names):
            j.is_training_ad = True


# ----------------------------------------------------------------- distance
def _haversine(a: tuple, b: tuple) -> float:
    (la1, lo1), (la2, lo2) = [(math.radians(x), math.radians(y)) for x, y in (a, b)]
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def geocode(net: Net, place: str) -> tuple | None:
    """Town / postcode -> (lat, lon) via postcodes.io (free, cached for a month)."""
    place = (place or "").split(",")[0].strip()
    if not place or _has(place, "remote"):
        return None
    if re.fullmatch(r"[A-Za-z]{1,2}\d[A-Za-z\d]?\s*\d[A-Za-z]{2}", place):
        body = net.get_json(f"https://api.postcodes.io/postcodes/{place.replace(' ', '')}", ttl_hours=720)
        r = (body or {}).get("result") or {}
    else:
        body = net.get_json("https://api.postcodes.io/places", {"q": place, "limit": 1}, ttl_hours=720)
        r = ((body or {}).get("result") or [{}])[0]
    return (r["latitude"], r["longitude"]) if r.get("latitude") else None


def set_distance(job: Job, net: Net, profile: dict, home: tuple | None) -> None:
    gm = profile.get("greater_manchester") or []
    point = (job.lat, job.lon) if job.lat and job.lon else geocode(net, job.location)
    if point and home:
        job.distance_km = round(_haversine(home, point), 1)
    job.in_gm = any(_has(job.location, t) for t in gm) or bool(point and _haversine(MANCHESTER, point) <= 20)


# ----------------------------------------------------------------- employer facts
def _squash(s: str) -> str:
    s = re.sub(r"[^A-Z0-9]", "", (s or "").upper().replace("&", "AND"))
    return re.sub(r"(LIMITED|LTD|PLC|LLP|UKLIMITED|UKLTD)$", "", s)


def match_employer(net: Net, name: str) -> dict | None:
    """Companies House facts for an employer name (exact name match only)."""
    key = os.environ.get("CH_API_KEY")
    if not key or not name:
        return None
    base = "https://api.company-information.service.gov.uk"
    body = net.get_json(f"{base}/search/companies", {"q": name, "items_per_page": 5}, auth=(key, ""), ttl_hours=720)
    hit = next((i for i in (body or {}).get("items") or []
                if _squash(i.get("title")) == _squash(name) and i.get("company_status") == "active"), None)
    if not hit:
        return None
    prof = net.get_json(f"{base}/company/{hit['company_number']}", auth=(key, ""), ttl_hours=720) or {}
    acc = ((prof.get("accounts") or {}).get("last_accounts") or {}).get("type", "")
    created = prof.get("date_of_creation") or hit.get("date_of_creation") or ""
    sic = prof.get("sic_codes") or []
    age = date.today().year - int(created[:4]) if created[:4].isdigit() else None
    return {"number": hit["company_number"], "size": acc.replace("-", " "), "age": age, "sic": sic,
            "agency": bool(set(sic) & AGENCY_SIC)}


def enrich(jobs: list[Job], net: Net, cfg: dict, profile: dict) -> None:
    hp = profile.get("home", {})
    home = geocode(net, hp.get("postcode") or hp.get("town", ""))
    well = [w.lower() for w in cfg.get("well_known_employers", [])]
    for j in jobs:
        classify(j, profile)
        set_distance(j, net, profile, home)
        j.well_known = any(_has(j.employer, w) for w in well)
    mark_training_providers(jobs, cfg)
    ch = cfg.get("companies_house", {})
    if not ch.get("enabled", True) or not os.environ.get("CH_API_KEY"):
        log.warning("Companies House key not set — employer facts skipped")
        return
    names = list(dict.fromkeys(j.employer for j in jobs if j.employer and (j.is_tech or j.is_everyday)))
    facts = {n: match_employer(net, n) for n in names[: int(ch.get("max_lookups", 300))]}
    for j in jobs:
        f = facts.get(j.employer)
        if f:
            apply_facts(j, f)


def apply_facts(job: Job, f: dict) -> None:
    """Companies House facts onto a job. A company's own career page is never an agency
    (short brand names can match a different company on Companies House)."""
    if job.source == "Career page":
        return
    job.company_number, job.employer_size, job.employer_age = f["number"], f["size"], f["age"]
    job.is_agency = job.is_agency or f["agency"]
