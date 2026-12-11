"""Hybrid, explainable resume-to-job scoring.

Score (0-100) = weighted mean of the components below. A component the job does not use
(no must-haves, no minimum years...) is dropped and the remaining weights renormalised.

  must_have     skills the job requires; credit depends on where the evidence is
  requirements  each requirement line matched to resume evidence (semantic embeddings)
  experience    years from the merged work timeline vs. the job's minimum
  nice_to_have  preferred skills
  keywords      BM25 coverage of the job's informative terms (stable corpus IDF)
  education     highest education level vs. the job's minimum

Name, gender, age, photo, religion, caste, marital status and institution names are never
used by any component.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .documents import JobDoc, ResumeDoc
from .experience import EDUCATION_LEVELS, merged_months
from .lexical import CorpusStats, bm25_coverage, query_terms
from .semantic import chunk_resume, embed, match_requirements, requirement_lines
from .skills import SECTION_STRENGTH, implied_by, skills_in_text, taxonomy
from .text import fold, tokenize

ENGINE_VERSION = "hybrid-2026.12"

DEFAULT_WEIGHTS = {
    "must_have": 35,
    "requirements": 25,
    "experience": 15,
    "nice_to_have": 8,
    "keywords": 12,
    "education": 5,
}
LABELS = {
    "must_have": "Must-have skills",
    "requirements": "Job requirements",
    "experience": "Experience",
    "nice_to_have": "Nice-to-have skills",
    "keywords": "Keyword relevance",
    "education": "Education",
}
KIND_WEIGHT = {"must": 1.0, "resp": 0.7, "nice": 0.5}
IMPLIED_CREDIT = 0.5


def band(score: int) -> tuple[str, str]:
    if score >= 75:
        return "strong", "Strong match"
    if score >= 60:
        return "good", "Good match"
    if score >= 40:
        return "partial", "Partial match"
    return "low", "Low match"


@dataclass
class SkillCredit:
    skill: str
    credit: float
    status: str  # "matched", "listed", "implied", "missing"
    evidence: str = ""
    section: str = ""
    via: str = ""

    def as_dict(self) -> dict:
        return {"skill": self.skill, "credit": round(self.credit, 2), "status": self.status,
                "evidence": self.evidence, "section": self.section, "via": self.via}


def _credit_skills(wanted: list[str], resume: ResumeDoc) -> list[SkillCredit]:
    have = set(resume.skills)
    implied = implied_by(have)
    folded_text = fold(resume.text)
    tax = taxonomy()
    out = []
    for name in wanted:
        hit = resume.skills.get(name)
        if hit:
            strength = SECTION_STRENGTH.get(hit.section, 0.75)
            status = "matched" if hit.section in ("experience", "projects", "summary", "certifications",
                                                  "achievements") else "listed"
            out.append(SkillCredit(name, strength if status == "listed" else 1.0, status,
                                   hit.evidence, hit.section))
            continue
        if name in implied:
            out.append(SkillCredit(name, IMPLIED_CREDIT, "implied", via=implied[name]))
            continue
        if fold(name) not in tax:
            # A recruiter-entered skill outside the taxonomy: plain text search.
            rx = re.compile(r"(?<![a-z0-9])" + re.escape(fold(name)) + r"(?![a-z0-9])")
            m = rx.search(folded_text)
            if m:
                lo = max(0, m.start() - 60)
                out.append(SkillCredit(name, 0.9, "matched", resume.text[lo:m.end() + 60].replace("\n", " ")))
                continue
        out.append(SkillCredit(name, 0.0, "missing"))
    return out


def job_requirement_vectors(job: JobDoc):
    """Embed a job's requirement lines once; reuse for every resume in a batch."""
    reqs = requirement_lines(job.lines)
    return reqs, embed([r for r, _ in reqs]) if reqs else None


def score_resume(job: JobDoc, resume: ResumeDoc, stats: CorpusStats | None = None,
                 weights: dict | None = None, job_vectors=None) -> dict:
    stats = stats or CorpusStats()
    weights = {**DEFAULT_WEIGHTS, **(weights or {})}
    components: dict[str, dict] = {}
    strengths: list[str] = []
    gaps: list[str] = []
    tips: list[str] = []

    # 1. Must-have skills --------------------------------------------------
    must = _credit_skills(job.must_have, resume)
    if must:
        s = sum(c.credit for c in must) / len(must)
        met = [c for c in must if c.status in ("matched", "listed")]
        missing = [c for c in must if c.status == "missing"]
        implied = [c for c in must if c.status == "implied"]
        components["must_have"] = {"score": s, "summary": f"{len(met)} of {len(must)} must-have skills found"
                                   + (f", {len(implied)} partially (related skill)" if implied else "")}
        if met:
            strengths.append("Has " + ", ".join(c.skill for c in met[:6]) + (" and more" if len(met) > 6 else ""))
        if missing:
            gaps.append("Missing must-have: " + ", ".join(c.skill for c in missing))
            tips.append("If you have used " + ", ".join(c.skill for c in missing[:4])
                        + ", say so in an experience bullet with a concrete result.")
        for c in implied:
            gaps.append(f"{c.skill} not mentioned; {c.via} suggests related knowledge")
        listed = [c for c in must if c.status == "listed"]
        if listed:
            tips.append("These appear only in your skills list; show where you used them: "
                        + ", ".join(c.skill for c in listed[:5]) + ".")

    # 2. Requirement lines (semantic) ----------------------------------------
    chunks = chunk_resume([(l.text, l.section) for l in resume.sections.lines])
    if job_vectors is None:
        reqs, req_vecs = job_requirement_vectors(job)
    else:
        reqs, req_vecs = job_vectors
    req_matches, method = match_requirements(reqs, chunks, req_vectors=req_vecs)
    if req_matches:
        total_w = sum(KIND_WEIGHT.get(m.kind, 0.5) for m in req_matches)
        s = sum(m.score * KIND_WEIGHT.get(m.kind, 0.5) for m in req_matches) / total_w
        covered = sum(1 for m in req_matches if m.score >= 0.5)
        components["requirements"] = {
            "score": s, "method": method,
            "summary": f"{covered} of {len(req_matches)} job requirements clearly covered",
        }
        weak = [m for m in req_matches if m.score < 0.3 and m.kind == "must"]
        if weak:
            gaps.append(f"{len(weak)} stated requirement(s) have little supporting evidence")

    # 3. Experience ------------------------------------------------------------
    exp = resume.experience
    relevant_years = None
    if exp.roles:
        wanted = set(job.must_have) | set(job.nice_to_have)
        title_terms = set(tokenize(job.title))
        relevant = [r for r in exp.roles
                    if wanted & set(skills_in_text(r.block)) or (title_terms and title_terms & set(tokenize(r.block)))]
        relevant_years = round(merged_months(relevant) / 12, 1)
    if job.min_years:
        if exp.years is None:
            s = 0.3
            summary = f"Job asks for {job.min_years:g}+ years; no dated work history found"
            gaps.append("Work history has no dates, so experience could not be measured")
            tips.append("Add start and end dates (e.g. Jan 2021 - Present) to each role.")
        elif relevant_years is not None:
            # Relevant years count fully; other experience counts for a quarter.
            effective = relevant_years + 0.25 * max(0.0, exp.years - relevant_years)
            s = min(1.0, effective / job.min_years)
            summary = (f"{relevant_years:g} relevant years ({exp.years:g} total, from dated roles) "
                       f"vs {job.min_years:g}+ required")
            if relevant_years >= job.min_years:
                strengths.append(f"{relevant_years:g} years of relevant experience (needs {job.min_years:g}+)")
            elif exp.years >= job.min_years:
                gaps.append(f"{exp.years:g} years of experience, but only {relevant_years:g} in roles "
                            f"using this job's skills")
            else:
                gaps.append(f"{exp.years:g} years of experience; job asks for {job.min_years:g}+")
        else:
            s = min(1.0, exp.years / job.min_years) * 0.85  # stated, not evidenced by dates
            summary = f"{exp.years:g} years as stated in the resume vs {job.min_years:g}+ required"
            (strengths if exp.years >= job.min_years else gaps).append(
                f"States {exp.years:g} years of experience (job asks for {job.min_years:g}+)")
        components["experience"] = {"score": s, "summary": summary}

    # 4. Nice-to-have ----------------------------------------------------------
    nice = _credit_skills(job.nice_to_have, resume)
    if nice:
        s = sum(c.credit for c in nice) / len(nice)
        got = [c for c in nice if c.status != "missing"]
        components["nice_to_have"] = {"score": s, "summary": f"{len(got)} of {len(nice)} preferred skills found"}
        if got:
            strengths.append("Bonus skills: " + ", ".join(c.skill for c in got[:5]))

    # 5. Keywords (BM25) ------------------------------------------------------
    query = query_terms(job.tokens, stats)
    lex = bm25_coverage(query, resume.tokens, stats)
    if query:
        components["keywords"] = {"score": lex.score,
                                  "summary": f"{len(lex.matched)} of {len(query)} key terms from the job found"}

    # 6. Education ---------------------------------------------------------------
    if job.education_level:
        lvl = resume.education.level
        if lvl >= job.education_level:
            s = 1.0
        elif lvl == job.education_level - 1:
            s = 0.5
        else:
            s = 0.0
        need = EDUCATION_LEVELS[job.education_level]
        components["education"] = {"score": s, "summary": f"{resume.education.label} (job asks for {need})"}
        if s < 1.0:
            gaps.append(f"Education: job asks for {need}")

    # Combine ----------------------------------------------------------------------
    active = {k: v for k, v in components.items() if weights.get(k, 0) > 0}
    total_w = sum(weights[k] for k in active) or 1
    breakdown = []
    total = 0.0
    for key in DEFAULT_WEIGHTS:
        if key not in active:
            continue
        w = weights[key] / total_w
        contribution = active[key]["score"] * w * 100
        total += contribution
        breakdown.append({
            "key": key, "label": LABELS[key], "score": round(active[key]["score"], 3),
            "weight": round(w * 100, 1), "points": round(contribution, 1),
            "summary": active[key]["summary"], "method": active[key].get("method"),
        })
    final = int(round(total))
    band_key, band_label = band(final)

    wc = resume.word_count
    if wc < 80:
        confidence = "low"
        gaps.insert(0, "Very little text could be read; the file may be a scanned image")
        tips.insert(0, "Upload a text-based PDF or DOCX (not a scan or photo).")
    elif wc < 200 or len(resume.sections.found) < 3 or method == "overlap":
        confidence = "medium"
    else:
        confidence = "high"

    return {
        "engine": ENGINE_VERSION,
        "score": final,
        "band": band_key,
        "band_label": band_label,
        "confidence": confidence,
        "meets_all_must_haves": all(c.status in ("matched", "listed") for c in must),
        "breakdown": breakdown,
        "must_have": [c.as_dict() for c in must],
        "nice_to_have": [c.as_dict() for c in nice],
        "requirements": [m.as_dict() for m in sorted(req_matches, key=lambda m: m.score)],
        "requirements_method": method,
        "keywords": {
            "matched": [t for t, _ in sorted(lex.matched, key=lambda x: -x[1])[:15]],
            "missing": [t for t, _ in sorted(lex.missing, key=lambda x: -x[1])[:15]],
        },
        "experience": {**exp.as_dict(), "relevant_years": relevant_years},
        "required_years": job.min_years,
        "education": resume.education.as_dict(),
        "required_education": job.education_level,
        "strengths": strengths,
        "gaps": gaps,
        "tips": tips,
        "profile": resume.profile_dict(),
    }
