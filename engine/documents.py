"""Parsed views of a resume and of a job description."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .experience import (EDUCATION_LEVELS, EducationInfo, ExperienceInfo, parse_education,
                         parse_experience, required_education, required_years)
from .sections import Sectioned, classify_jd_line, split_sections
from .skills import SkillHit, find_skills, skills_in_text
from .text import tokenize, word_count

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?<![\w])(\+?\d[\d\s().\-]{7,}\d)(?![\w])")
URL_RE = re.compile(r"(?:https?://|www\.)\S+|(?:linkedin\.com|github\.com)/\S+", re.I)


def extract_email(text: str) -> str:
    m = EMAIL_RE.search(text)
    return m.group(0) if m else ""


def extract_phone(text: str) -> str:
    first = ""
    for m in PHONE_RE.finditer(text):
        s = m.group(1).strip()
        digits = re.sub(r"\D", "", s)
        if re.search(r"(19|20)\d{2}\s*-\s*(19|20)\d{2}", s):
            continue  # a date range, not a phone number
        if 10 <= len(digits) <= 15:
            if s.startswith("+"):
                return s
            first = first or s
    return first


def extract_links(text: str) -> list[str]:
    return list(dict.fromkeys(m.group(0).rstrip(".,;)") for m in URL_RE.finditer(text)))[:6]


_NOT_NAME = re.compile(r"(resume|curriculum|vitae|\bcv\b|@|\d|www|http|profile|objective|summary)", re.I)


def guess_name(doc: Sectioned) -> str:
    for line in doc.lines[:6]:
        text = line.text.strip()
        words = text.split()
        if 2 <= len(words) <= 4 and not _NOT_NAME.search(text) and all(w[:1].isalpha() for w in words):
            if sum(1 for w in words if w[:1].isupper()) >= len(words) - 1:
                return text.title() if text.isupper() else text
    return ""


@dataclass
class ResumeDoc:
    text: str
    sections: Sectioned
    skills: dict[str, SkillHit]
    experience: ExperienceInfo
    education: EducationInfo
    tokens: list[str]
    email: str = ""
    phone: str = ""
    name: str = ""
    links: list[str] = field(default_factory=list)

    @property
    def word_count(self) -> int:
        return word_count(self.text)

    def profile_dict(self) -> dict:
        return {
            "name": self.name, "email": self.email, "phone": self.phone, "links": self.links,
            "skills": sorted(self.skills),
            "sections": self.sections.found,
            "experience": self.experience.as_dict(),
            "education": self.education.as_dict(),
            "word_count": self.word_count,
        }


def parse_resume(text: str) -> ResumeDoc:
    doc = split_sections(text, "resume")
    return ResumeDoc(
        text=text,
        sections=doc,
        skills=find_skills(doc),
        experience=parse_experience(doc),
        education=parse_education(doc),
        tokens=tokenize(text),
        email=extract_email(text),
        phone=extract_phone(text),
        name=guess_name(doc),
        links=extract_links(text),
    )


@dataclass
class JobDoc:
    """A job description plus the recruiter's structured requirements."""
    text: str
    title: str = ""
    must_have: list[str] = field(default_factory=list)
    nice_to_have: list[str] = field(default_factory=list)
    min_years: float | None = None
    education_level: int | None = None
    lines: list[tuple[str, str]] = field(default_factory=list)  # (text, kind)
    tokens: list[str] = field(default_factory=list)


def analyze_job(text: str, title: str = "") -> JobDoc:
    """Infer structured requirements from a free-text job description."""
    doc = split_sections(text, "jd")
    classified = [(line.text, classify_jd_line(line)) for line in doc.lines]
    has_sections = any(kind in ("must", "nice", "resp") for _, kind in classified)

    must: list[str] = []
    nice: list[str] = []
    for line_text, kind in classified:
        found = skills_in_text(line_text)
        if kind == "nice":
            nice.extend(found)
        elif kind == "must" or not has_sections:
            must.extend(found)
        elif kind == "resp":
            # Tools named in responsibilities are expected but weigh like nice-to-haves.
            nice.extend(found)
    title_skills = skills_in_text(title) if title else []
    must = list(dict.fromkeys(title_skills + must))
    nice = [s for s in dict.fromkeys(nice) if s not in must]

    req_text = "\n".join(t for t, k in classified if k in ("must", "intro", "resp")) or text
    edu = required_education(req_text)
    return JobDoc(
        text=text,
        title=title,
        must_have=must[:20],
        nice_to_have=nice[:20],
        min_years=required_years(req_text) or required_years(text),
        education_level=edu,
        lines=classified,
        # Keyword scoring uses requirement/responsibility lines, not benefits or "about us".
        tokens=tokenize((title + "\n") * 2 + (
            "\n".join(t for t, k in classified if k in ("must", "nice", "resp")) if has_sections else text)),
    )


def job_suggestions(text: str, title: str = "") -> dict:
    """What the job form auto-fills from a pasted description."""
    job = analyze_job(text, title)
    return {
        "must_have": job.must_have,
        "nice_to_have": job.nice_to_have,
        "min_years": job.min_years,
        "education_level": job.education_level,
        "education_label": EDUCATION_LEVELS.get(job.education_level or 0),
    }


# ---------------------------------------------------------------------------
# Blind screening
# ---------------------------------------------------------------------------

_PERSONAL_LINE = re.compile(
    r"^\s*(date of birth|d\.?o\.?b|birth ?date|age|gender|sex|marital status|religion|caste|ethnicity|"
    r"nationality|citizenship(?: no\.?| number)?|father'?s name|mother'?s name|husband'?s name|"
    r"spouse|blood group|height|weight|permanent address|temporary address|address|passport no)\b.*$",
    re.I | re.M,
)
_GENDER_WORDS = re.compile(r"\b(he|she|him|her|his|hers|mr|mrs|male|female)\b\.?", re.I)


def redact(text: str, name: str = "") -> str:
    """Remove identity and protected attributes for blind screening.

    South Asian CVs often include date of birth, religion, caste, marital status and
    parents' names: none of these may influence hiring, so they are removed.
    """
    t = _PERSONAL_LINE.sub("[personal detail removed]", text)
    t = EMAIL_RE.sub("[email]", t)
    t = URL_RE.sub("[link]", t)
    t = PHONE_RE.sub(lambda m: "[phone]" if len(re.sub(r"\D", "", m.group(1))) >= 10 else m.group(0), t)
    if name:
        for part in sorted(set(name.split()), key=len, reverse=True):
            if len(part) > 1:
                t = re.sub(rf"\b{re.escape(part)}\b", "[name]", t, flags=re.I)
    t = _GENDER_WORDS.sub("[-]", t)
    return t
