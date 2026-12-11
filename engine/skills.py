"""Skill matching against the taxonomy, with evidence and implication links."""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

from .sections import Sectioned
from .skills_data import TAXONOMY
from .text import fold


@dataclass(frozen=True)
class Skill:
    name: str
    category: str
    aliases: tuple[str, ...]
    implies: tuple[str, ...]


@dataclass
class SkillHit:
    skill: str
    category: str
    section: str
    evidence: str
    count: int

    def as_dict(self) -> dict:
        return {"skill": self.skill, "category": self.category, "section": self.section,
                "evidence": self.evidence, "count": self.count}


@lru_cache(maxsize=1)
def taxonomy() -> dict[str, Skill]:
    skills: dict[str, Skill] = {}
    for raw in TAXONOMY.strip().splitlines():
        raw = raw.strip()
        if not raw or raw.startswith("#"):
            continue
        name, category, aliases, implies = (part.strip() for part in raw.split("|"))
        alias_list = [a.strip() for a in aliases.split(",") if a.strip()]
        if fold(name) not in {fold(a.lstrip("=")) for a in alias_list}:
            alias_list.insert(0, name.lower())
        implies_list = tuple(i.strip() for i in implies.split(",") if i.strip())
        skills[fold(name)] = Skill(name, category, tuple(alias_list), implies_list)
    return skills


def canonical(name: str) -> str | None:
    """Map free text ("k8s", "ReactJS") to a canonical skill name, if known."""
    key = fold(name.strip())
    tax = taxonomy()
    if key in tax:
        return tax[key].name
    for skill in tax.values():
        for alias in skill.aliases:
            if alias.startswith("="):
                if alias[1:] == name.strip():
                    return skill.name
            elif fold(alias) == key:
                return skill.name
    return None


def _alias_pattern(alias: str) -> str:
    # Flexible separators: "node.js" matches "nodejs", "node js", "node.js".
    prefix = ""
    if alias[:1] in ".-/":  # ".net" must keep its dot, or it would match "net profit"
        prefix, alias = r"(?:\.|dot[\s]?)", alias[1:]
    pieces = re.split(r"([\s.\-/])", alias)
    out = [prefix]
    for piece in pieces:
        if piece in (" ", ".", "-", "/"):
            out.append(r"[\s.\-/]?")
        elif piece:
            out.append(re.escape(piece))
    return "".join(out)


@lru_cache(maxsize=1)
def _matchers() -> list[tuple[Skill, re.Pattern | None, re.Pattern | None]]:
    out = []
    for skill in taxonomy().values():
        folded = [a for a in skill.aliases if not a.startswith("=")]
        exact = [a[1:] for a in skill.aliases if a.startswith("=")]
        boundary_l, boundary_r = r"(?<![a-z0-9+#])", r"(?![a-z0-9+#])"
        ci = (re.compile(boundary_l + "(?:" + "|".join(_alias_pattern(fold(a)) for a in
                                                       sorted(folded, key=len, reverse=True)) + ")" + boundary_r)
              if folded else None)
        cs = (re.compile(r"(?<![A-Za-z0-9+#])(?:" + "|".join(re.escape(a) for a in exact) + r")(?![A-Za-z0-9+#])")
              if exact else None)
        out.append((skill, ci, cs))
    return out


# Strength of evidence by section: a skill used in experience/projects is stronger
# evidence than a skill that only appears in a keyword list.
SECTION_STRENGTH = {
    "experience": 1.0, "projects": 0.95, "certifications": 0.9, "summary": 0.85,
    "skills": 0.8, "achievements": 0.85, "education": 0.75, "header": 0.7,
    "languages": 0.8, "personal": 0.5,
}
_SECTION_PRIORITY = ["experience", "projects", "certifications", "achievements", "summary",
                     "skills", "education", "languages", "header", "personal"]


def _clip(text: str, start: int, end: int, width: int = 140) -> str:
    if len(text) <= width:
        return text
    mid = (start + end) // 2
    lo = max(0, mid - width // 2)
    hi = min(len(text), lo + width)
    snippet = text[lo:hi].strip()
    return ("…" if lo > 0 else "") + snippet + ("…" if hi < len(text) else "")


def find_skills(doc: Sectioned) -> dict[str, SkillHit]:
    """Return canonical skill name -> best hit (strongest section, with an evidence snippet)."""
    hits: dict[str, SkillHit] = {}
    folded_lines = [(line, fold(line.text)) for line in doc.lines]
    for skill, ci, cs in _matchers():
        best: SkillHit | None = None
        count = 0
        for line, folded in folded_lines:
            m = ci.search(folded) if ci else None
            if not m and cs:
                m = cs.search(line.text)
            if not m:
                continue
            count += 1
            rank = _SECTION_PRIORITY.index(line.section) if line.section in _SECTION_PRIORITY else 99
            if best is None or rank < (_SECTION_PRIORITY.index(best.section)
                                       if best.section in _SECTION_PRIORITY else 99):
                best = SkillHit(skill.name, skill.category, line.section,
                                _clip(line.text, m.start(), m.end()), 0)
        if best:
            best.count = count
            hits[skill.name] = best
    return hits


def skills_in_text(text: str) -> list[str]:
    """Canonical skill names in free text, in order of first appearance."""
    folded = fold(text)
    found = []
    for skill, ci, cs in _matchers():
        m = ci.search(folded) if ci else None
        if not m and cs:
            m = cs.search(text)
        if m:
            found.append((m.start(), skill.name))
    found.sort()
    return [name for _, name in found]


def implied_by(have: set[str]) -> dict[str, str]:
    """Skills implied (transitively) by the skills a candidate has: implied -> source skill."""
    tax = taxonomy()
    implied: dict[str, str] = {}
    frontier = [(name, name) for name in have]
    while frontier:
        name, source = frontier.pop()
        skill = tax.get(fold(name))
        if not skill:
            continue
        for parent in skill.implies:
            if parent not in have and parent not in implied:
                implied[parent] = source
                frontier.append((parent, source))
    return implied


def parse_skill_list(text: str) -> list[str]:
    """Parse a recruiter-entered list ("Python, k8s; React") into canonical names (unknowns kept)."""
    out: list[str] = []
    for part in re.split(r"[,;\n]+", text or ""):
        part = part.strip(" -•\t")
        if not part:
            continue
        name = canonical(part) or part.strip()
        if name.lower() not in {o.lower() for o in out}:
            out.append(name)
    return out
