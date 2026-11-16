"""Fixes found on the iProov "Cyber Security Engineer" job (2026-11-16): snippet-only adverts, false 'remote',
junk pay figures and a duplicate posted as "<title> at <employer>"."""
from datetime import date
from pathlib import Path

from enrich import classify
from models import Job, job_key, load_profile
from score import _mid, score_jobs
from sources import _remote, parse_adzuna
from store import dedupe

PROF = load_profile(Path(__file__).resolve().parent.parent / "profiles" / "example.yaml")
TODAY = date(2026, 11, 16)
IPROOV = ("Cyber Security Engineer About iProov iProov provides science-based biometric solutions that enable the "
          "world's most security-conscious organizations to streamline secure remote onboarding and authentication "
          "for digital and physical access. Trusted by leading governments, including the U.S. Department of Homela…")


def _adzuna(id_, title, desc, loc="UK", smin=None, smax=None):
    return parse_adzuna({"id": id_, "title": title, "company": {"display_name": "iProov"}, "description": desc,
                         "location": {"display_name": loc}, "salary_min": smin, "salary_max": smax})


# 1. snippet-only adverts --------------------------------------------------------------
def test_adzuna_cut_off_description_is_snippet_only():
    assert _adzuna("1", "Cyber Security Engineer", IPROOV).snippet_only
    assert not _adzuna("2", "SOC Analyst", "Short complete advert. Apply now.").snippet_only


def test_snippet_only_job_capped_at_good():
    j = Job(source="Adzuna", source_id="1", title="Graduate SOC Analyst", location="Manchester",
            salary_min=40000, salary_max=45000, posted=TODAY, snippet_only=True)
    classify(j, PROF)
    j.in_gm = True
    full = Job(**{**j.__dict__, "snippet_only": False, "source_id": "2"})
    score_jobs([j, full], PROF, TODAY)
    assert full.band == "Strong"                       # same job with the full advert can still be Strong
    assert j.band == "Good" and j.score <= 59
    assert any("full advert not read" in m for m in j.misfit)


def test_merge_with_full_text_copy_clears_snippet_only():
    a = Job(source="Adzuna", source_id="1", title="SOC Analyst", employer="Acme", location="Leeds", snippet_only=True)
    b = Job(source="Reed", source_id="9", title="SOC Analyst", employer="Acme", location="Leeds",
            description="Full advert. 2 to 3 years experience.")
    (m,) = dedupe([a, b])
    assert not m.snippet_only


# 2. remote -----------------------------------------------------------------------------
def test_remote_onboarding_product_is_not_a_remote_job():
    assert _remote("Cyber Security Engineer", IPROOV, "UK") == ""


def test_remote_and_hybrid_phrases():
    assert _remote("Remote SOC Analyst") == "remote"                       # short field: the word is enough
    assert _remote("SOC Analyst", "We are a security company. " * 5 + "This is a fully remote role.") == "remote"
    assert _remote("SOC Analyst", "You will work remotely with occasional travel to our offices in Leeds.") == "remote"
    assert _remote("Cloud Engineer", "Design and secure hybrid cloud platforms for our customers across the UK.") == ""
    assert _remote("Analyst", "Hybrid working: 2 days a week in our Manchester office, the rest from home.") == "hybrid"


# 3. junk pay -------------------------------------------------------------------------------
def test_impossible_pay_is_ignored():
    j = _adzuna("3", "Cyber Security Engineer", IPROOV, smin=0, smax=5)
    assert j.salary_min is None and j.salary_max is None
    assert j.salary_text == "" and _mid(j) is None
    real = Job(source="Reed", source_id="4", title="IT Support", salary_min=13.5, salary_max=15)
    assert real.salary_text == "£13.50–£15.00/hr"                         # real hourly rates are kept


# 4. "<title> at <employer>" duplicates ---------------------------------------------------------
def test_title_at_employer_gives_same_key():
    a = Job(source="Adzuna", source_id="1", title="Cyber Security Engineer at iProov", employer="iProov", location="Leeds")
    b = Job(source="Adzuna", source_id="2", title="Cyber Security Engineer", employer="iProov", location="Leeds")
    assert job_key(a) == job_key(b)


def test_uk_wide_repost_merges_into_town_copy():
    town = _adzuna("5959435892", "Cyber Security Engineer", IPROOV.replace("world's", "world’s"),
                   loc="Waterloo, South East London", smin=40000, smax=45000)
    repost = _adzuna("5967033894", "Cyber Security Engineer at iProov", IPROOV, smin=0, smax=5)
    out = dedupe([town, repost])
    assert len(out) == 1
    assert out[0].location.startswith("Waterloo") and out[0].salary_min == 40000


def test_uk_wide_different_advert_stays_separate():
    town = Job(source="Adzuna", source_id="1", title="SOC Analyst", employer="Acme", location="Leeds",
               description="Night shift SOC analyst for our Leeds centre.")
    other = Job(source="Adzuna", source_id="2", title="SOC Analyst", employer="Acme", location="UK",
                description="Remote SOC analyst for our national team, days only.")
    assert len(dedupe([town, other])) == 2
