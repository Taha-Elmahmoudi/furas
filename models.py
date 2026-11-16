"""The Job record every source is turned into, plus settings loaders."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import yaml

LEGAL = re.compile(r"\b(ltd|limited|plc|llp|uk|group|the)\b")


@dataclass
class Job:
    source: str
    source_id: str
    title: str
    employer: str = ""
    location: str = ""
    lat: float | None = None
    lon: float | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    salary_estimated: bool = False
    contract_type: str = ""      # permanent / contract / temporary
    contract_time: str = ""      # full_time / part_time
    posted: date | None = None
    closes: date | None = None
    description: str = ""
    apply_url: str = ""
    category: str = ""
    remote: str = ""             # remote / hybrid / ""
    cyber_employer: bool = False # from config: a cyber specialist, so most of its roles are cyber roles
    snippet_only: bool = False   # only the start of the advert is known (Adzuna cuts descriptions short)
    # --- added by enrich / score / store ---
    key: str = ""
    other_links: list = field(default_factory=list)
    is_tech: bool = False
    is_graduate: bool = False
    is_everyday: bool = False
    is_contract: bool = False    # day / hourly rate contract (pay is not a salary)
    is_training_ad: bool = False # paid training course advertised as a job
    role_group: str = ""
    distance_km: float | None = None
    in_gm: bool = False
    company_number: str = ""
    employer_size: str = ""
    employer_age: int | None = None
    is_agency: bool = False
    well_known: bool = False
    requirements: dict = field(default_factory=dict)
    score: int = 0
    band: str = ""
    reasons: list = field(default_factory=list)
    misfit: list = field(default_factory=list)
    relocate: bool = False
    high_pay: bool = False
    first_seen: date | None = None
    new: bool = False

    def __post_init__(self):
        # a pay figure under £10 can't be a real hourly rate, day rate or salary (e.g. Adzuna's "£0-£5"): drop it
        if self.salary_min is not None and self.salary_min < 10:
            self.salary_min = None
        if self.salary_max is not None and self.salary_max < 10:
            self.salary_max = None

    @property
    def salary_text(self) -> str:
        lo, hi = self.salary_min, self.salary_max
        if not lo and not hi:
            return ""
        top = hi or lo
        unit = "" if top >= 2000 else "/day" if top >= 200 else "/hr"     # Reed gives contract rates as-is
        fmt = lambda v: "" if not v else f"£{v / 1000:.0f}k" if not unit else f"£{v:.0f}" if unit == "/day" else f"£{v:.2f}"
        text = fmt(lo) if lo == hi or not hi else (f"{fmt(lo)}–{fmt(hi)}" if lo else fmt(hi))
        return text + unit + (" (estimate)" if self.salary_estimated else "")


def _norm(s: str) -> str:
    s = LEGAL.sub(" ", (s or "").lower())
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def title_core(title: str, employer: str) -> str:
    """Normalised title without a trailing "at <employer>" ("Cyber Security Engineer at iProov")."""
    t, e = _norm(title), _norm(employer)
    return t[: -len(f" at {e}")] if e and t.endswith(f" at {e}") else t


def job_key(job: Job) -> str:
    """Same job from two sites -> same key: employer | title | town.
    (store.dedupe adds "#2" to the title part when one source posts two different jobs under the same title.)"""
    town = (job.location or "").split(",")[0]
    return f"{_norm(job.employer)}|{title_core(job.title, job.employer)}|{_norm(town)}"


def load_config(path: Path) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}


def load_profile(path: Path) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
