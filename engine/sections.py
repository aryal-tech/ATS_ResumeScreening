"""Split resumes and job descriptions into logical sections."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .text import fold

RESUME_SECTIONS: dict[str, tuple[str, ...]] = {
    "summary": ("summary", "professional summary", "profile", "career objective", "objective",
                "about me", "career summary", "personal statement", "executive summary"),
    "skills": ("skills", "technical skills", "core skills", "key skills", "skill set", "skillset",
               "competencies", "core competencies", "technologies", "tools", "tools and technologies",
               "tools & technologies", "technical proficiency", "it skills", "computer skills",
               "areas of expertise", "expertise", "tech stack"),
    "experience": ("experience", "work experience", "professional experience", "employment history",
                   "work history", "employment", "career history", "relevant experience",
                   "internship", "internships", "internship experience", "professional background",
                   "job experience", "working experience"),
    "projects": ("projects", "academic projects", "personal projects", "key projects", "project work",
                 "major projects", "selected projects"),
    "education": ("education", "academic background", "academic qualification", "academic qualifications",
                  "educational qualification", "educational qualifications", "qualifications",
                  "education and training", "academics", "academic details", "academic profile"),
    "certifications": ("certifications", "certification", "certificates", "licenses",
                       "licenses and certifications", "courses", "trainings", "training",
                       "training and certifications", "professional development"),
    "achievements": ("achievements", "awards", "accomplishments", "honors", "honours",
                     "awards and achievements", "extracurricular activities", "activities"),
    "languages": ("languages", "language proficiency", "languages known"),
    "personal": ("personal details", "personal information", "personal profile", "personal data",
                 "declaration", "references", "reference", "hobbies", "interests"),
}

JD_SECTIONS: dict[str, tuple[str, ...]] = {
    "must": ("requirements", "required skills", "required qualifications", "qualifications",
             "must have", "must-have", "must have skills", "must-have skills", "what you'll need",
             "what you will need", "what we're looking for", "what we are looking for", "who you are",
             "skills required", "required", "minimum qualifications", "basic qualifications",
             "eligibility", "eligibility criteria", "key requirements", "job requirements",
             "skills and qualifications", "skills & qualifications", "you have", "ideal candidate",
             "candidate profile", "desired profile", "job specification", "skills"),
    "nice": ("preferred", "preferred skills", "preferred qualifications", "nice to have", "nice-to-have",
             "good to have", "bonus", "bonus points", "bonus points for", "desirable", "plus",
             "added advantage", "it would be great if", "additional skills"),
    "resp": ("responsibilities", "key responsibilities", "duties", "job responsibilities", "role",
             "the role", "role overview", "what you'll do", "what you will do", "job description",
             "your responsibilities", "key duties", "about the role", "job duties", "scope of work"),
    "other": ("benefits", "perks", "what we offer", "about us", "about the company", "company overview",
              "how to apply", "compensation", "salary", "location", "why join us", "equal opportunity"),
}


def _alias_index(table: dict[str, tuple[str, ...]]) -> dict[str, str]:
    index = {}
    for key, aliases in table.items():
        for alias in aliases:
            index[alias] = key
    return index


_RESUME_INDEX = _alias_index(RESUME_SECTIONS)
_JD_INDEX = _alias_index(JD_SECTIONS)


@dataclass
class Line:
    no: int
    text: str
    section: str


@dataclass
class Sectioned:
    lines: list[Line] = field(default_factory=list)

    def section_text(self, *names: str) -> str:
        return "\n".join(l.text for l in self.lines if l.section in names)

    def has(self, name: str) -> bool:
        return any(l.section == name for l in self.lines)

    @property
    def found(self) -> list[str]:
        seen: list[str] = []
        for l in self.lines:
            if l.section not in seen:
                seen.append(l.section)
        return seen


_HEAD_CLEAN = re.compile(r"^[\s\-#*>|:=_]+|[\s\-#*>|:=_.]+$")


def _heading_key(line: str, index: dict[str, str]) -> str | None:
    if len(line) > 60:
        return None
    raw = _HEAD_CLEAN.sub("", line)
    candidate = fold(raw).strip()
    candidate = re.sub(r"\s+", " ", candidate)
    if not candidate or len(candidate.split()) > 6:
        return None
    if candidate in index:
        return index[candidate]
    # "SKILLS:" style headings with trailing content: "Skills: Python, SQL"
    return None


def _inline_heading(line: str, index: dict[str, str]) -> tuple[str, str] | None:
    """Detect 'Skills: Python, SQL' style lines: heading plus content on one line."""
    m = re.match(r"^\s*([A-Za-z][A-Za-z &'/-]{2,40}?)\s*[:\-]\s+(.+)$", line)
    if not m:
        return None
    key = index.get(fold(m.group(1)).strip())
    if key:
        return key, m.group(2)
    return None


def split_sections(text: str, kind: str = "resume") -> Sectioned:
    index = _RESUME_INDEX if kind == "resume" else _JD_INDEX
    current = "header" if kind == "resume" else "intro"
    out = Sectioned()
    for no, raw in enumerate(text.splitlines()):
        line = raw.strip()
        if not line:
            continue
        key = _heading_key(line, index)
        if key:
            current = key
            continue
        inline = _inline_heading(line, index)
        if inline:
            key, rest = inline
            out.lines.append(Line(no, rest, key))
            current = key
            continue
        out.lines.append(Line(no, line, current))
    return out


_NICE_HINT = re.compile(
    r"\b(preferred|nice to have|nice-to-have|good to have|is a plus|a plus|bonus|added advantage|"
    r"advantageous|desirable|optional|would be great|familiarity with)\b",
    re.I,
)
_MUST_HINT = re.compile(r"\b(must|required|mandatory|essential|minimum|at least|should have|need to have)\b", re.I)


def classify_jd_line(line: Line) -> str:
    """Return 'must', 'nice', 'resp' or 'other' for a job-description line."""
    if _NICE_HINT.search(line.text):
        return "nice"
    if line.section in ("must", "nice", "resp", "other"):
        if line.section in ("resp", "intro") and _MUST_HINT.search(line.text):
            return "must"
        return line.section
    if _MUST_HINT.search(line.text):
        return "must"
    return "intro"
