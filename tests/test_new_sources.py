from datetime import date

from sources import (career_job_is_uk, parse_nhs_xml, parse_pinpoint, parse_smartrecruiters, parse_workable,
                     parse_workday)

NHS_XML = """<?xml version='1.0' encoding='UTF-8'?><nhsJobs><vacancyDetails><id>5699510</id>
<reference>C9372-26-0538</reference><title>Cyber Security Analyst</title><description>An exciting opportunity</description>
<employer>Calderdale and Huddersfield NHS Foundation Trust</employer><type>Permanent</type>
<salary>£32073.00 to £39043.00</salary><closeDate>2026-11-12</closeDate><postDate>2026-11-02T08:08:47.946143941</postDate>
<url>https://beta.jobs.nhs.uk/candidate/jobadvert/C9372-26-0538</url><locations><location>Elland, HX5 9JP</location></locations>
</vacancyDetails></nhsJobs>"""


def test_parse_nhs():
    [j] = parse_nhs_xml(NHS_XML)
    assert j.source == "NHS Jobs" and j.title == "Cyber Security Analyst"
    assert j.employer.startswith("Calderdale") and j.location == "Elland, HX5 9JP"
    assert (j.salary_min, j.salary_max) == (32073, 39043)
    assert j.posted == date(2026, 11, 2) and j.closes == date(2026, 11, 12)
    assert j.contract_type == "permanent" and j.apply_url.endswith("C9372-26-0538")


def test_parse_nhs_bad_xml_is_empty():
    assert parse_nhs_xml("not xml") == [] and parse_nhs_xml("") == []


def test_parse_pinpoint_uk_only():
    uk = {"id": "1", "title": "SOC Analyst", "url": "https://n/1", "description": "<p>Detect</p>",
          "workplace_type": "hybrid", "employment_type": "full_time", "deadline_at": "2026-12-01T00:00:00Z",
          "location": {"name": "GBR Manchester Hardman Boulevard", "city": "Manchester"}}
    nl = {**uk, "id": "2", "location": {"name": "NLD Rijswijk", "city": "Rijswijk"}}
    j, raw = parse_pinpoint(uk, "NCC Group")
    assert j.location == "Manchester Hardman Boulevard" and j.remote == "hybrid" and j.closes == date(2026, 12, 1)
    assert career_job_is_uk(j, raw) and not career_job_is_uk(*parse_pinpoint(nl, "NCC Group"))


def test_parse_smartrecruiters():
    it = {"id": "744", "name": "Security Analyst", "releasedDate": "2026-11-09T14:41:55.925Z",
          "company": {"identifier": "AJBell1"}, "typeOfEmployment": {"label": "Full-time"},
          "location": {"city": "Manchester", "country": "gb", "remote": False, "hybrid": True}}
    j, raw = parse_smartrecruiters(it, "AJ Bell")
    assert j.title == "Security Analyst" and j.location == "Manchester" and j.remote == "hybrid"
    assert j.posted == date(2026, 11, 9) and j.apply_url == "https://jobs.smartrecruiters.com/AJBell1/744"
    assert career_job_is_uk(j, raw)


def test_parse_workable():
    it = {"title": "SOC Analyst", "shortcode": "A1", "url": "https://apply.workable.com/j/A1", "published_on": "2026-10-14",
          "telecommuting": False, "employment_type": "Full-time", "city": "London", "country": "United Kingdom",
          "locations": [{"countryCode": "GB", "city": "London"}]}
    j, raw = parse_workable(it, "Bridewell")
    assert j.location == "London" and j.posted == date(2026, 10, 14) and career_job_is_uk(j, raw)


def test_parse_workday_detail():
    info = {"id": "x", "title": "Penetration Tester", "jobDescription": "<p>Test things</p>", "location": "Manchester",
            "additionalLocations": ["Leeds Wellington Place"], "startDate": "2026-11-09", "endDate": "2026-12-08",
            "timeType": "Full time", "externalUrl": "https://lbg.wd3.myworkdayjobs.com/LBG_Careers/job/x",
            "jobRequisitionLocation": {"country": {"alpha2Code": "GB"}}}
    j, raw = parse_workday(info, "Lloyds Banking Group")
    assert j.title == "Penetration Tester" and j.location == "Manchester, Leeds Wellington Place"
    assert j.posted == date(2026, 11, 9) and j.closes == date(2026, 12, 8) and j.description == "Test things"
    assert career_job_is_uk(j, raw)


def test_parse_oracle_with_detail():
    from sources import oracle_list_url, parse_oracle
    item = {"Id": "2367", "Title": "Cyber Security Analyst", "PrimaryLocation": "Leeds, United Kingdom",
            "PrimaryLocationCountry": "GB", "PostedDate": "2026-11-02", "ShortDescriptionStr": "Protect the Bank"}
    detail = {"ExternalPostedEndDate": "2026-11-23T23:55:00+00:00", "ExternalDescriptionStr": "<p>Full advert</p>",
              "workLocation": [{"TownOrCity": "Leeds", "Country": "GB"}],
              "requisitionFlexFields": [{"Prompt": "Base Salary", "Value": "circa £50,320 - £56,000"}]}
    j, raw = parse_oracle(item, detail, "eoff.fa.em1.ukg.oraclecloud.com", "CX_1001", "Bank of England")
    assert j.title == "Cyber Security Analyst" and j.location == "Leeds"
    assert j.posted == date(2026, 11, 2) and j.closes == date(2026, 11, 23)
    assert (j.salary_min, j.salary_max) == (50320, 56000) and j.description == "Full advert"
    assert j.apply_url == "https://eoff.fa.em1.ukg.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1001/job/2367"
    assert career_job_is_uk(j, raw)
    u = oracle_list_url("h.example", "CX", "cyber security", offset=25)
    assert "siteNumber=CX" in u and "keyword=%22cyber%20security%22" in u and "offset=25" in u


def test_parse_oracle_without_detail_uses_list_fields():
    from sources import parse_oracle
    item = {"Id": "1", "Title": "Identity Engineer", "PrimaryLocation": "United Kingdom",
            "PrimaryLocationCountry": "GB", "PostedDate": "2026-11-01", "ShortDescriptionStr": "Identity Engineer"}
    j, raw = parse_oracle(item, {}, "hcnq.fa.em2.oraclecloud.com", "CX", "Co-op")
    assert j.location == "United Kingdom" and j.closes is None and career_job_is_uk(j, raw)


def test_parse_teamtailor_json_feed_item():
    from sources import parse_teamtailor
    it = {"id": "uuid-1", "title": "Penetration Tester", "url": "https://securecareers.worknest.com/jobs/8123379-penetration-tester",
          "date_published": "2026-11-09T17:51:21+00:00", "content_html": "<p>Test networks</p>",
          "_jobposting": {"identifier": {"value": 8123379}, "employmentType": "FULL_TIME",
                          "jobLocation": [{"address": {"addressLocality": "Stevenage", "addressCountry": "GB"}}]}}
    j, raw = parse_teamtailor(it, "Pentest People")
    assert j.title == "Penetration Tester" and j.location == "Stevenage" and j.posted == date(2026, 11, 9)
    assert j.description == "Test networks" and j.source_id == "tt8123379" and career_job_is_uk(j, raw)


def test_parse_bae_wordpress_job():
    from sources import parse_wordpress_job
    it = {"id": 55, "date": "2026-11-03T10:00:00", "link": "https://jobsearch.baesystems.com/job/cyber-analyst-00138798",
          "title": {"rendered": "Graduate Cyber Analyst &#8211; 2027"}, "content": {"rendered": "<p>Defend</p>"},
          "acf": {"job_title": "", "location_from_ats": "Frimley", "city_1": "Frimley", "location_country_iso": "GB",
                  "job_requisition_id": "00138798", "workplace_type": "Hybrid"}}
    j, raw = parse_wordpress_job(it, "BAE Systems")
    assert j.title == "Graduate Cyber Analyst – 2027" and j.location == "Frimley" and j.remote == "hybrid"
    assert j.posted == date(2026, 11, 3) and j.description == "Defend" and career_job_is_uk(j, raw)


class _Net:
    """Fake Net: answers each URL from a table (missing = no response)."""
    def __init__(self, answers):
        self.answers = answers

    def get_json(self, url, params=None, **kw):
        return next((v for k, v in self.answers.items() if k in url), None)

    post_json = get_json
    get_text = get_json


def test_career_page_with_zero_jobs_warns(caplog):
    import logging
    from sources import career_pages
    cfg = {"career_pages": [{"employer": "Monzo", "type": "greenhouse", "token": "monzo"},
                            {"employer": "Wise", "type": "greenhouse", "token": "wise"},
                            {"employer": "Lloyds", "type": "workday", "tenant": "lbg", "site": "LBG_Careers"}]}
    monzo = {"id": 1, "title": "SOC Analyst", "absolute_url": "https://m/1", "location": {"name": "London"}}
    net = _Net({"monzo": {"jobs": [monzo]}, "wise": {"jobs": []}})       # Lloyds never answers
    warnings = []
    with caplog.at_level(logging.WARNING, logger="furas"):
        out = career_pages(net, cfg, warnings)
    assert [j.employer for j in out] == ["Monzo"]
    assert "Career page for Wise (greenhouse/wise) returned 0 jobs — the site may have changed" in caplog.text
    assert "Career page for Lloyds (workday/lbg) did not respond" in caplog.text
    assert len(warnings) == 2 and warnings[0].startswith("Career page for Wise") and "Lloyds" in warnings[1]
