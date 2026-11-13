from datetime import date, timedelta

from alerts import pick_alerts
from models import Job

TODAY = date(2026, 11, 2)


def j(title, band, posted=None, closes=None, grad=False, new=True, score=80):
    return Job(source="x", source_id=title, title=title, band=band, posted=posted, closes=closes,
               is_graduate=grad, new=new, score=score)


def test_pick_alerts_rules_and_limit():
    strong_today = [j(f"SOC {i}", "Strong", posted=TODAY) for i in range(8)]
    closing = j("Grad scheme", "Good", closes=TODAY + timedelta(days=5), grad=True, new=False, score=55)
    low = j("Low job", "Low", posted=TODAY, score=10)
    old_strong = j("Old strong", "Strong", posted=TODAY - timedelta(days=9), new=False)
    picked = pick_alerts(strong_today + [closing, low, old_strong], TODAY, limit=5)
    assert len(picked) <= 5
    assert closing in picked                      # deadline alerts come first
    assert low not in picked and old_strong not in picked
