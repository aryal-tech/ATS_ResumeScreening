"""ATS-readability checks for job seekers (the free resume checker)."""
from __future__ import annotations

import re

from .documents import ResumeDoc

ACTION_VERBS = {
    "achieved", "analyzed", "analysed", "built", "created", "delivered", "designed", "developed", "drove",
    "established", "executed", "generated", "grew", "implemented", "improved", "increased", "launched",
    "led", "managed", "negotiated", "optimized", "optimised", "organized", "organised", "planned",
    "reduced", "resolved", "spearheaded", "streamlined", "supervised", "trained", "won", "automated",
    "coordinated", "mentored", "migrated", "prepared", "conducted", "handled", "maintained", "audited",
}


def _check(key: str, label: str, status: str, detail: str, weight: int) -> dict:
    return {"key": key, "label": label, "status": status, "detail": detail, "weight": weight}


def resume_checks(resume: ResumeDoc) -> dict:
    """Return a 0-100 ATS-readability score and a list of pass/warn/fail checks."""
    checks = []
    wc = resume.word_count
    found = set(resume.sections.found)

    if wc < 80:
        checks.append(_check("text", "Readable text", "fail",
                             f"Only {wc} words could be read. ATS software cannot read scanned images; "
                             "export your resume as a text PDF or DOCX.", 20))
    else:
        checks.append(_check("text", "Readable text", "pass", f"{wc} words extracted.", 20))

    checks.append(_check("email", "Email address", "pass" if resume.email else "fail",
                         resume.email or "No email found. Put it at the top in plain text.", 8))
    checks.append(_check("phone", "Phone number", "pass" if resume.phone else "warn",
                         resume.phone or "No phone number found. Include one with country code (e.g. +977).", 5))

    for key, label, weight in (("experience", "Work experience section", 12),
                               ("education", "Education section", 8),
                               ("skills", "Skills section", 10)):
        ok = key in found
        checks.append(_check(f"section_{key}", label, "pass" if ok else ("warn" if key != "experience" else "fail"),
                             "Found." if ok else f"No clear '{label.split(' section')[0]}' heading. "
                             "Use standard headings so ATS can find it.", weight))

    if resume.experience.method == "timeline":
        checks.append(_check("dates", "Dated work history", "pass",
                             f"{len(resume.experience.roles)} dated role(s), about {resume.experience.years:g} years.", 10))
    else:
        checks.append(_check("dates", "Dated work history", "warn",
                             "Add start and end dates to each role (e.g. Mar 2021 - Present).", 10))

    if 300 <= wc <= 1100:
        checks.append(_check("length", "Length", "pass", f"{wc} words: a good length.", 6))
    elif wc > 1100:
        checks.append(_check("length", "Length", "warn",
                             f"{wc} words. Most recruiters skim; aim for 1-2 pages (400-900 words).", 6))
    else:
        checks.append(_check("length", "Length", "warn",
                             f"{wc} words is short. Add results and responsibilities for each role.", 6))

    bullets = [l.text for l in resume.sections.lines if l.section in ("experience", "projects")]
    quantified = [b for b in bullets if re.search(r"\d+\s*(%|percent|x\b|k\b|lakh|crore|million|users|clients|"
                                                  r"customers|people|team|npr|rs\.?|inr|usd|\$)", b, re.I)]
    checks.append(_check("numbers", "Measurable results",
                         "pass" if len(quantified) >= 2 else "warn",
                         f"{len(quantified)} line(s) with numbers." if len(quantified) >= 2 else
                         "Add numbers: 'Reduced processing time by 30%', 'Managed a team of 6'.", 9))

    verbs = {w for b in bullets for w in re.findall(r"[a-z]+", b.lower()[:40])} & ACTION_VERBS
    checks.append(_check("verbs", "Action verbs", "pass" if len(verbs) >= 3 else "warn",
                         ("Uses " + ", ".join(sorted(verbs)[:6]) + ".") if len(verbs) >= 3 else
                         "Start bullets with action verbs: led, built, improved, reduced.", 6))

    n_skills = len(resume.skills)
    checks.append(_check("skills", "Recognisable skills", "pass" if n_skills >= 6 else "warn",
                         f"{n_skills} skills recognised." if n_skills >= 6 else
                         f"Only {n_skills} skills recognised. Name tools and skills explicitly.", 6))

    personal = re.search(r"(?im)^\s*(religion|caste|marital status|father'?s name|blood group)\b", resume.text)
    checks.append(_check("personal", "No unnecessary personal details", "warn" if personal else "pass",
                         "Remove religion, caste, marital status and parents' names; they are not needed "
                         "and can invite bias." if personal else "Good.", 0))

    earned = sum(c["weight"] * (1.0 if c["status"] == "pass" else 0.5 if c["status"] == "warn" else 0)
                 for c in checks)
    possible = sum(c["weight"] for c in checks) or 1
    return {"score": int(round(earned / possible * 100)), "checks": checks}
