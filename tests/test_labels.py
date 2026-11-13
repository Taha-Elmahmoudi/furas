from datetime import date

from labels import BANDS, append_labels, evaluate, key_of, main, pick_for_labelling, read_jobs, read_labels
from models import Job
from sheet import IDX, write_workbook


def r(title, band, score=50, emp="Acme Ltd", loc="Manchester"):
    d = {"title": title, "employer": emp, "location": loc, "band": band, "score": score}
    return {**d, "key": key_of(d)}


def test_evaluate_precision_recall_and_misses():
    rows = [r("S1", "Strong", 70), r("S2", "Strong", 65), r("S3", "Strong", 62), r("G1", "Good", 50),
            r("T1", "Stretch", 35), r("L1", "Low", 10), r("L2", "Low", 5)]
    labels = [{**rows[0], "label": "apply"}, {**rows[1], "label": "no"}, {**rows[2], "label": "maybe"},
              {**rows[3], "label": "apply"}, {**rows[4], "label": "apply", "note": "great fit"},
              {**rows[5], "label": "no"}, {**rows[6], "label": ""}, {**rows[6], "label": "huh"}]
    res = evaluate(rows, labels)
    assert res["n"] == 6 and res["skipped"] == 1 and res["stale"] == 0
    assert res["counts"]["Strong"] == {"apply": 1, "maybe": 1, "no": 1}
    assert res["precision_strong"] == 1 / 3                       # 1 apply of 3 Strong
    assert res["recall"] == 2 / 3                                  # S1 + G1 of the 3 applies; T1 is missed
    assert [(m["title"], m["why"]) for m in res["misses"]] == [("T1", "apply but scored low"), ("S2", "no but scored Strong")]
    assert res["misses"][0]["note"] == "great fit"


def test_evaluate_uses_current_band_and_keeps_stale_rows():
    old = r("SOC Analyst", "Low", 20)
    labels = [{**old, "label": "apply"}, {**r("Gone job", "Strong", 80), "label": "apply"}]
    now = [r("SOC Analyst", "Strong", 75)]                         # rescored since it was labelled
    res = evaluate(now, labels)
    assert res["counts"]["Strong"]["apply"] == 2 and res["stale"] == 1 and res["misses"] == []
    nokey = [{"title": "SOC Analyst", "employer": "ACME LIMITED", "location": "Manchester, UK", "label": "no"}]
    assert evaluate(now, nokey)["counts"]["Strong"]["no"] == 1    # matched by title+employer+location
    empty = evaluate([], [])
    assert empty["precision_strong"] is None and empty["recall"] is None


def test_pick_for_labelling_spreads_across_bands():
    rows = [r(f"{b} {i}", b) for b in BANDS for i in range(30)]
    picked = pick_for_labelling(rows, 20, set())
    assert len(picked) == 20
    assert {b: sum(p["band"] == b for p in picked) for b in BANDS} == {"Strong": 6, "Good": 6, "Stretch": 5, "Low": 3}
    assert len({p["key"] for p in picked}) == 20
    assert pick_for_labelling(rows, 20, set(), seed=1) != picked   # a different seed picks different jobs
    already = {p["key"] for p in picked}
    again = pick_for_labelling(rows, 10, already)
    assert len(again) == 10 and not already & {p["key"] for p in again}


def test_pick_for_labelling_fills_short_bands():
    rows = [r(f"S {i}", "Strong") for i in range(2)] + [r(f"G {i}", "Good") for i in range(40)]
    picked = pick_for_labelling(rows, 10, set())
    assert len(picked) == 10 and sum(p["band"] == "Strong" for p in picked) == 2
    assert len(pick_for_labelling(rows[:3], 10, set())) == 3


def _book(tmp_path):
    jobs = [Job(source="Reed", source_id="1", title="SOC Analyst", employer="Acme Ltd", location="Manchester, UK",
                apply_url="https://reed/1", other_links=["https://adzuna/1"], score=70, band="Strong"),
            Job(source="Reed", source_id="2", title="Receptionist", employer="Bee Ltd", location="Oldham",
                score=12, band="Low")]
    path = tmp_path / "Furas Jobs.xlsx"
    write_workbook(path, jobs, [], {"name": "Taha"}, {"today": date(2026, 11, 2)})
    return path


def test_read_jobs_from_real_workbook(tmp_path):
    assert {"Score", "Fit", "Job title", "Employer", "Location", "Apply", "Other links"} <= set(IDX)
    rows = read_jobs(_book(tmp_path))
    assert [x["title"] for x in rows] == ["SOC Analyst", "Receptionist"]
    soc = rows[0]
    assert soc["employer"] == "Acme Ltd" and soc["location"] == "Manchester, UK" and soc["band"] == "Strong"
    assert soc["score"] == 70 and soc["link"] == "https://reed/1" and soc["key"] == "acme|soc analyst|manchester"
    assert rows[1]["link"] == "" and rows[1]["band"] == "Low"


def test_export_then_check_round_trip(tmp_path, capsys):
    book, csv_path = _book(tmp_path), tmp_path / "labels" / "labels.csv"
    assert main(["export", "--n", "5", "--workbook", str(book), "--labels", str(csv_path)]) == 0
    rows = read_labels(csv_path)
    assert [x["title"] for x in rows] == ["SOC Analyst", "Receptionist"] and rows[0]["label"] == ""
    assert main(["export", "--workbook", str(book), "--labels", str(csv_path)]) == 0
    assert len(read_labels(csv_path)) == 2                         # nothing added twice
    rows[0]["label"], rows[1]["label"] = "apply", "no"
    csv_path.write_text("")
    append_labels(csv_path, rows)
    assert main(["check", "--workbook", str(book), "--labels", str(csv_path)]) == 0
    out = capsys.readouterr().out
    assert "Precision of Strong (apply / all Strong): 100%" in out and "Recall" in out and "misses" not in out
