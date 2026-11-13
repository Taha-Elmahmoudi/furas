from datetime import date
from pathlib import Path

from enrich import classify
from models import Job, load_profile
from score import score_jobs

PROF = load_profile(Path(__file__).resolve().parent.parent / "profiles" / "example.yaml")
TODAY = date(2026, 11, 2)


def make(title, location, in_gm=False, dist=None, smin=None, smax=None, posted=None, employer="Acme", desc=""):
    j = Job(source="x", source_id=title + location, title=title, employer=employer, location=location,
            salary_min=smin, salary_max=smax, posted=posted, description=desc)
    classify(j, PROF)
    j.in_gm, j.distance_km = in_gm, dist
    return j


def test_gm_beats_bristol_but_both_present():
    gm = make("Graduate SOC Analyst", "Manchester", in_gm=True, dist=12, smin=30000, smax=32000, posted=TODAY)
    bri = make("Graduate SOC Analyst", "Bristol", dist=250, smin=30000, smax=32000, posted=TODAY)
    jobs = [gm, bri]
    score_jobs(jobs, PROF, TODAY)
    assert gm.score > bri.score
    assert bri.score > 0 and bri.band          # still scored and reported


def test_senior_role_flagged():
    s = make("Senior Threat Intelligence Analyst", "Manchester", in_gm=True)
    score_jobs([s], PROF, TODAY)
    assert "senior role" in " ".join(s.misfit)


def test_missing_data_does_not_crash():
    j = Job(source="x", source_id="z", title="Cyber Security Analyst")
    classify(j, PROF)
    score_jobs([j], PROF, TODAY)
    assert 0 <= j.score <= 100 and j.band


def test_high_paid_london_role_is_relocate():
    roles = [make("Cyber Security Analyst", "Leeds", dist=60, smin=30000, smax=32000) for _ in range(3)]
    ldn = make("Cyber Security Analyst", "London", dist=260, smin=60000, smax=70000)
    score_jobs(roles + [ldn], PROF, TODAY)
    assert ldn.high_pay and ldn.relocate


def test_everyday_ranked_by_distance():
    near = make("Receptionist", "Oldham", dist=2, smin=23000)
    far = make("Receptionist", "Leeds", dist=55, smin=23000)
    score_jobs([near, far], PROF, TODAY)
    assert near.score > far.score


def test_staff_engineer_is_senior():
    s = make("Staff Software Engineer, Security", "Remote")
    score_jobs([s], PROF, TODAY)
    assert "senior role" in " ".join(s.misfit)


def test_contract_rate_is_not_high_pay():
    perm = [make(f"SOC Analyst {i}", "Leeds", smin=30000 + i * 1000, smax=32000 + i * 1000) for i in range(6)]
    con = make("SOC Analyst - Contract - Outside IR35", "London", smin=143000, smax=156000)
    score_jobs(perm + [con], PROF, TODAY)
    assert con.is_contract and not con.high_pay
    assert "contract" in " ".join(con.misfit)


def test_training_course_advert_ranks_below_real_job():
    real = make("Trainee SOC Analyst", "Manchester", in_gm=True, posted=TODAY)
    ad = make("Cyber Security Analyst - Training Course", "Manchester", in_gm=True, posted=TODAY)
    score_jobs([real, ad], PROF, TODAY)
    assert ad.is_training_ad and ad.score < real.score - 15
    assert "training" in " ".join(ad.misfit)


def test_students_only_internship_scores_lower():
    a = make("Cyber Security Intern", "Manchester", in_gm=True, desc="Open to recent graduates")
    b = make("Cyber Security Intern", "Leeds", in_gm=True, desc="Only for students in their penultimate year")
    score_jobs([a, b], PROF, TODAY)
    assert b.score < a.score and "current students" in " ".join(b.misfit)


# ----------------------------------------------------------------- caps: disqualifiers cap the score, never filter
def strong(desc="", title="Graduate SOC Analyst"):
    return make(title, "Manchester", in_gm=True, dist=5, smin=30000, smax=32000, posted=TODAY, desc=desc)


def test_students_only_caps_at_low():
    j = strong("Only for students in their penultimate year")
    score_jobs([j], PROF, TODAY)
    assert j.score <= 29 and j.band == "Low"
    assert "for current students only (you've graduated)" in j.misfit


def test_years_required_caps_by_amount():
    ok, three, five = strong(), strong("3+ years in a SOC"), strong("5 years experience required")
    score_jobs([ok, three, five], PROF, TODAY)
    assert ok.score > 44
    assert 29 < three.score <= 44 and "asks for 3+ years' experience" in three.misfit
    assert five.score <= 29 and five.band == "Low" and "asks for 5+ years' experience" in five.misfit


def test_senior_titles_cap_at_low():
    for t in ["Head of Cyber Security", "CISO", "BISO - Retail", "Senior Threat Intelligence Analyst",
              "Security Operations Manager", "Principal Security Engineer", "SOC Team Leader"]:
        j = make(t, "Manchester", in_gm=True, dist=5, smin=30000, smax=32000, posted=TODAY)
        score_jobs([j], PROF, TODAY)
        assert j.score <= 29 and j.band == "Low" and "senior role" in j.misfit, t


def test_graduate_lead_title_is_not_capped_as_senior():
    for t in ["Graduate Lead Developer", "Graduate Manager Programme - Technology", "Junior Security Architect"]:
        j = make(t, "Manchester", in_gm=True, dist=5, smin=30000, smax=32000, posted=TODAY)
        score_jobs([j], PROF, TODAY)
        assert j.score > 29 and "senior role" not in j.misfit, t


def test_clearance_held_caps_but_eligible_does_not():
    held = strong("You must currently hold active SC clearance")
    elig = strong("You must be eligible to obtain SC clearance")
    score_jobs([held, elig], PROF, TODAY)
    assert held.score <= 29 and held.band == "Low" and "must already hold SC clearance" in held.misfit
    assert elig.score > 29 and not any("already hold" in m for m in elig.misfit)
    assert any("SC clearance" in m for m in elig.misfit)      # still mentioned as a note


def test_uk_nationality_is_informational_only():
    j = strong("Applicants must be a British citizen")
    score_jobs([j], PROF, TODAY)
    assert j.score > 44 and "UK nationality / residency requirement: check" in j.misfit


def test_capped_job_still_scored_and_banded():
    j = strong("Penultimate year students only. 5 years experience. Must already hold DV.", title="Head of Security")
    score_jobs([j], PROF, TODAY)
    assert j.score <= 29 and j.band == "Low"
    assert len([m for m in j.misfit if "already hold" in m or "senior" in m or "students" in m or "years" in m]) == 4
