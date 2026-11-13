from pathlib import Path

from enrich import classify, extract_requirements, is_agency_name
from models import Job, load_profile

PROF = load_profile(Path(__file__).resolve().parent.parent / "profiles" / "example.yaml")


def test_requirements_sc_security_plus_years():
    r = extract_requirements("Must hold SC clearance and CompTIA Security+, 3+ years in a SOC")
    assert r["clearance"] == "SC"
    assert "Security+" in r["certs"]
    assert r["years"] == 3


def test_requirements_dv_and_right_to_work():
    r = extract_requirements("Candidates must be eligible for DV. Must have the right to work in the UK, no sponsorship.")
    assert r["clearance"] == "DV"
    assert r["right_to_work"] == "no sponsorship"


def test_requirements_empty():
    r = extract_requirements("")
    assert r == {"certs": [], "clearance": "", "years": None, "students_only": False, "degree": False,
                 "right_to_work": "", "driving": False, "clearance_held": False, "uk_nationality": False}


def test_clearance_already_held_is_detected():
    for t in ["You must currently hold SC clearance", "Active SC clearance is essential", "Existing DV required",
              "Candidates must already hold DV", "You will hold a current SC clearance", "Must hold SC clearance"]:
        r = extract_requirements(t)
        assert r["clearance"] and r["clearance_held"], t


def test_clearance_you_can_obtain_is_not_held():
    for t in ["Must be eligible to obtain SC clearance", "Willing to undergo SC clearance", "Ability to obtain DV",
              "You will be required to obtain SC clearance", "Candidates must be eligible for DV",
              "Must hold or be willing to undergo SC clearance"]:
        r = extract_requirements(t)
        assert r["clearance"] and not r["clearance_held"], t
    assert not extract_requirements("No clearance needed, already hold a degree")["clearance_held"]


def test_uk_nationality_requirement_is_detected():
    for t in ["Must be a British citizen", "UK nationals only", "Sole UK nationality required", "UK nationality essential",
              "You must have resided in the UK for the last 5 years", "Requires 10 years UK residency"]:
        assert extract_requirements(t)["uk_nationality"], t
    assert not extract_requirements("Right to work in the UK required")["uk_nationality"]


def test_classify():
    g = Job(source="x", source_id="1", title="Graduate Cyber Security Analyst", location="Manchester")
    classify(g, PROF)
    assert g.is_tech and g.is_graduate and g.role_group == "SOC"
    e = Job(source="x", source_id="2", title="Receptionist", location="Oldham")
    classify(e, PROF)
    assert e.is_everyday and not e.is_tech
    r = Job(source="x", source_id="3", title="IT Support Analyst", location="Remote")
    classify(r, PROF)
    assert r.remote == "remote" and r.is_tech


def test_agency_name():
    assert is_agency_name("Hays Recruitment") and is_agency_name("Acme Resourcing Ltd")
    assert not is_agency_name("BAE Systems")


def test_career_page_employer_never_agency():
    from enrich import apply_facts
    j = Job(source="Career page", source_id="1", title="Security Engineer", employer="Elastic")
    apply_facts(j, {"number": "123", "size": "micro entity", "age": 3, "sic": ["78109"], "agency": True})
    assert not j.is_agency and not j.company_number
    r = Job(source="Reed", source_id="2", title="SOC Analyst", employer="Acme")
    apply_facts(r, {"number": "9", "size": "small", "age": 5, "sic": ["78109"], "agency": True})
    assert r.is_agency and r.company_number == "9"


def test_known_training_provider_flagged():
    from enrich import mark_training_providers
    from models import Job
    a = Job(source="x", source_id="1", title="Trainee Junior SOC Analyst", employer="ITOL Recruit")
    b = Job(source="x", source_id="2", title="SOC Analyst", employer="NCC Group")
    mark_training_providers([a, b], {"training_providers": ["ITOL Recruit"]})
    assert a.is_training_ad and not b.is_training_ad


def test_course_fee_wording_flags_training_ad():
    from enrich import classify
    from models import Job, load_profile
    from pathlib import Path
    prof = load_profile(Path(__file__).resolve().parent.parent / "profiles" / "example.yaml")
    j = Job(source="x", source_id="1", title="Trainee Cyber Security", employer="Someone",
            description="Job Guarantee. We will refund you up to 100% of your course fees.")
    classify(j, prof)
    assert j.is_training_ad


def test_fixed_term_apprenticeship_is_not_a_day_rate_contract():
    from enrich import classify
    from models import Job, load_profile
    from pathlib import Path
    prof = load_profile(Path(__file__).resolve().parent.parent / "profiles" / "example.yaml")
    j = Job(source="x", source_id="1", title="IT Apprentice - 18 month Fixed Term Contract", employer="Amazon")
    classify(j, prof)
    assert not j.is_contract


def test_students_only_advert_flagged():
    from enrich import extract_requirements
    assert extract_requirements("Open to students in their penultimate year of study")["students_only"]
    assert extract_requirements("You must be currently studying for a degree")["students_only"]
    assert not extract_requirements("Open to recent graduates")["students_only"]


def test_medical_forensic_roles_are_not_cyber():
    from enrich import classify
    from models import Job
    for t in ["Consultant - Forensic Psychiatrist", "Clinical and/or Forensic Psychologist", "Forensic Mental Health Nurse"]:
        j = Job(source="x", source_id=t, title=t)
        classify(j, PROF)
        assert j.role_group == "" and not j.is_tech, t
    d = Job(source="x", source_id="d", title="Digital Forensic Analyst")
    classify(d, PROF)
    assert d.role_group == "Forensics / incident response"


def test_cyber_specialist_employer_roles_count_as_cyber():
    from enrich import classify
    from models import Job
    a = Job(source="Career page", source_id="a", title="Falcon Complete Intern Graduate - Summer 2027",
            employer="CrowdStrike", cyber_employer=True)
    s = Job(source="Career page", source_id="s", title="Regional Sales Manager", employer="CrowdStrike", cyber_employer=True)
    b = Job(source="Career page", source_id="b", title="Business Development Manager", employer="Pentest People",
            cyber_employer=True)
    classify(b, PROF)
    assert not b.is_tech
    o = Job(source="Career page", source_id="o", title="Falcon Complete Intern Graduate", employer="Deliveroo")
    for j in (a, s, o):
        classify(j, PROF)
    assert a.is_tech and a.role_group == "Cyber (general)" and a.is_graduate
    assert not s.is_tech and not o.is_tech


def test_mental_health_trust_forensic_role_is_not_cyber():
    from enrich import classify
    from models import Job
    j = Job(source="NHS Jobs", source_id="n", title="Adult Forensic Consultant",
            employer="Greater Manchester Mental Health NHS Foundation Trust")
    classify(j, PROF)
    assert not j.is_tech
