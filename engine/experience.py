"""Work-history timeline and education parsing.

Experience is computed from the date ranges in the resume, merged so overlapping roles
are not double-counted. Bikram Sambat (Nepali calendar) years are converted to AD
approximately. If no ranges are found, an explicit "5+ years of experience" claim is used
as a lower-confidence fallback.
"""
from __future__ import annotations

import datetime as _dt
import re
from dataclasses import dataclass, field

from .sections import Sectioned

MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3, "apr": 4, "april": 4,
    "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "sept": 9,
    "september": 9, "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}
_MONTH_RE = "|".join(sorted(MONTHS, key=len, reverse=True))


def _date(p: str) -> str:
    return (rf"(?:(?<![a-z])(?P<{p}mon>{_MONTH_RE})\.?,?\s*'?(?P<{p}y1>(?:19|20)\d{{2}})"
            rf"|(?P<{p}mm>0?[1-9]|1[0-2])\s*[/.\-]\s*(?P<{p}y2>(?:19|20)\d{{2}})"
            rf"|(?P<{p}y3>(?:19|20)\d{{2}}))")


_PRESENT = r"(?P<present>present|current|currently|now|till date|to date|ongoing|today|till now|continuing)"
_RANGE_RE = re.compile(
    r"(?<!\d)" + _date("s_") + r"\s*(?:-|to|till|until|~)\s*(?:" + _date("e_") + "|" + _PRESENT + r")(?!\d)",
    re.I,
)
_CLAIM_RE = re.compile(
    r"(\d{1,2}(?:\.\d)?)\s*\+?\s*(?:years|yrs|year)\s*(?:of\s+)?(?:professional\s+|work\s+|industry\s+|"
    r"hands[\s-]on\s+|relevant\s+|total\s+)?(?:experience|exp)\b",
    re.I,
)
WORD_NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
                "nine": 9, "ten": 10, "twelve": 12, "fifteen": 15}


def _today() -> tuple[int, int]:
    d = _dt.date.today()
    return d.year, d.month


def _to_ad(year: int) -> tuple[int, bool]:
    """Convert a Bikram Sambat year (e.g. 2078) to AD (approx. -57). Returns (year, converted)."""
    this_year = _today()[0]
    if year > this_year + 1 and 2040 <= year <= 2100:
        return year - 57, True
    return year, False


def _date_from(m: re.Match, p: str, *, is_end: bool) -> tuple[int, int] | None:
    g = m.groupdict()
    if g.get(f"{p}mon") and g.get(f"{p}y1"):
        return int(g[f"{p}y1"]), MONTHS[g[f"{p}mon"].lower().rstrip(".")]
    if g.get(f"{p}mm") and g.get(f"{p}y2"):
        return int(g[f"{p}y2"]), int(g[f"{p}mm"])
    if g.get(f"{p}y3"):
        # Year only: count from January to January so "2019 - 2021" is 2 years.
        return int(g[f"{p}y3"]), 1
    return None


@dataclass
class Role:
    start: tuple[int, int]
    end: tuple[int, int]
    months: int
    line: str
    bs_converted: bool = False
    block: str = ""  # the role's description: date line plus following bullets

    def as_dict(self) -> dict:
        return {"start": f"{self.start[0]}-{self.start[1]:02d}", "end": f"{self.end[0]}-{self.end[1]:02d}",
                "months": self.months, "line": self.line[:160], "bs_converted": self.bs_converted}


@dataclass
class ExperienceInfo:
    years: float | None
    method: str  # "timeline", "claim" or "none"
    roles: list[Role] = field(default_factory=list)
    claimed_years: float | None = None

    def as_dict(self) -> dict:
        return {"years": self.years, "method": self.method, "claimed_years": self.claimed_years,
                "roles": [r.as_dict() for r in self.roles]}


def find_ranges(lines: list[tuple[str, str]]) -> list[Role]:
    """Find date ranges; each role's block runs until the next dated line."""
    now_y, now_m = _today()
    roles: list[Role] = []
    prev_text = ""
    for text, _section in lines:
        found_here = []
        for m in _RANGE_RE.finditer(text):
            start = _date_from(m, "s_", is_end=False)
            if not start:
                continue
            if m.group("present"):
                end = (now_y, now_m)
            else:
                end = _date_from(m, "e_", is_end=True)
                if not end:
                    continue
            sy, conv1 = _to_ad(start[0])
            ey, conv2 = _to_ad(end[0])
            start, end = (sy, start[1]), (ey, end[1])
            if end > (now_y, now_m):
                end = (now_y, now_m)
            months = (end[0] - start[0]) * 12 + (end[1] - start[1])
            if start[0] < 1970 or months < 0 or months > 50 * 12:
                continue
            found_here.append(Role(start, end, max(months, 1), text, conv1 or conv2,
                                   f"{prev_text}\n{text}".strip()))
        if found_here:
            roles.extend(found_here)
        elif roles:
            roles[-1].block += f"\n{text}"
        prev_text = text if not found_here else ""
    return roles


def merged_months(roles: list[Role]) -> int:
    spans = sorted((r.start[0] * 12 + r.start[1], r.end[0] * 12 + r.end[1]) for r in roles)
    total, cur_s, cur_e = 0, None, None
    for s, e in spans:
        if cur_s is None:
            cur_s, cur_e = s, e
        elif s <= cur_e:
            cur_e = max(cur_e, e)
        else:
            total += cur_e - cur_s
            cur_s, cur_e = s, e
    if cur_s is not None:
        total += cur_e - cur_s
    return total


def parse_experience(doc: Sectioned) -> ExperienceInfo:
    exp_lines = [(l.text, l.section) for l in doc.lines if l.section == "experience"]
    if not exp_lines:
        # No experience heading: use everything except education/certification lines.
        exp_lines = [(l.text, l.section) for l in doc.lines
                     if l.section not in ("education", "certifications", "personal", "achievements")]
    roles = find_ranges(exp_lines)
    claims = [float(m.group(1)) for l in doc.lines for m in _CLAIM_RE.finditer(l.text)]
    claimed = max(claims) if claims else None
    if roles:
        years = round(merged_months(roles) / 12, 1)
        return ExperienceInfo(years, "timeline", roles, claimed)
    if claimed is not None:
        return ExperienceInfo(claimed, "claim", [], claimed)
    return ExperienceInfo(None, "none", [], None)


_REQ_YEARS = [
    re.compile(r"(\d{1,2})\s*(?:\+|plus)?\s*(?:-|to|–)\s*(\d{1,2})\s*\+?\s*(?:years|yrs)", re.I),
    re.compile(r"(?:minimum|min\.?|at least|atleast|over|more than)\s*(?:of\s*)?(\d{1,2})\s*\+?\s*(?:years|yrs)", re.I),
    re.compile(r"(\d{1,2})\s*\+?\s*(?:years|yrs)(?:'|’)?\s*(?:of\s+)?(?:[\w-]+\s+){0,4}?(?:experience|exp)\b", re.I),
    re.compile(r"\b(" + "|".join(WORD_NUMBERS) + r")\s*\+?\s*(?:years|yrs)", re.I),
]


def required_years(text: str) -> float | None:
    """Minimum years of experience a job description asks for."""
    for rx in _REQ_YEARS:
        m = rx.search(text)
        if m:
            raw = m.group(1).lower()
            value = WORD_NUMBERS.get(raw)
            if value is None:
                value = float(raw)
            if 0 < value <= 30:
                return float(value)
    return None


# ---------------------------------------------------------------------------
# Education
# ---------------------------------------------------------------------------

EDUCATION_LEVELS = {
    0: "Not specified",
    1: "Secondary (SEE/SLC/10th)",
    2: "Higher secondary (+2/12th/A-levels)",
    3: "Diploma",
    4: "Bachelor's degree",
    5: "Master's degree",
    6: "Doctorate",
}

_EDU_PATTERNS = [
    (6, r"\b(ph\.?\s?d|doctorate|doctor of philosophy|d\.?\s?phil)\b"),
    (5, r"\b(master'?s?|m\.?\s?sc|m\.?\s?tech|m\.?\s?e\.|mba|m\.?\s?b\.?\s?s\.?|mca|m\.?\s?a\.|m\.?\s?com|"
        r"m\.?\s?phil|m\.?\s?ed|mph|llm|post[\s-]?graduate|pgdm)\b"),
    (4, r"\b(bachelor'?s?|b\.?\s?sc|b\.?\s?tech|b\.?\s?e\.?|b\.?\s?eng|bba|bbs|bbm|bca|bim|bit|b\.?\s?a\.|"
        r"b\.?\s?com|b\.?\s?ed|bsc\.?\s?csit|csit|mbbs|bds|llb|b\.?\s?arch|b\.?\s?pharm|undergraduate|"
        r"graduate degree|graduation)\b"),
    (3, r"\b(diploma|ctevt|polytechnic)\b"),
    (2, r"(\+2|\b(higher secondary|hseb|neb|intermediate|12th|xii|a[\s-]levels?|isc|hsc|pcl)\b)"),
    (1, r"\b(see|slc|secondary school|10th|matriculation|matric|o[\s-]levels?|ssc|school leaving)\b"),
]
_EDU_RES = [(lvl, re.compile(rx, re.I)) for lvl, rx in _EDU_PATTERNS]


@dataclass
class EducationInfo:
    level: int
    label: str
    evidence: str

    def as_dict(self) -> dict:
        return {"level": self.level, "label": self.label, "evidence": self.evidence}


def education_level(text_lines: list[str]) -> EducationInfo:
    best = (0, "")
    for line in text_lines:
        for lvl, rx in _EDU_RES:
            if lvl <= best[0]:
                break
            if rx.search(line):
                best = (lvl, line[:160])
                break
    return EducationInfo(best[0], EDUCATION_LEVELS[best[0]], best[1])


def parse_education(doc: Sectioned) -> EducationInfo:
    lines = [l.text for l in doc.lines if l.section == "education"]
    info = education_level(lines)
    if info.level == 0:
        info = education_level([l.text for l in doc.lines if l.section not in ("experience", "projects")])
    return info


def required_education(text: str) -> int | None:
    """Lowest education level a job description asks for ("Bachelor's or Master's" -> Bachelor's)."""
    found = [lvl for lvl, rx in _EDU_RES if lvl >= 3 and rx.search(text)]
    if not found:
        return None
    return min(found)


def clean_years(value) -> float | None:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if v > 0 else None
