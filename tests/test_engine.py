"""Engine tests: no database needed."""
import os
import unittest
from pathlib import Path

from engine import CorpusStats, analyze_job, parse_resume, redact, resume_checks, score_resume
from engine.experience import parse_experience, required_education, required_years
from engine.sections import split_sections
from engine.skills import canonical, implied_by, parse_skill_list, skills_in_text
from engine.text import light_stem, tokenize

FIX = Path(__file__).parent / "fixtures"


def load(name):
    return (FIX / name).read_text(encoding="utf-8")


class SkillTests(unittest.TestCase):
    def test_aliases_map_to_canonical(self):
        self.assertEqual(canonical("k8s"), "Kubernetes")
        self.assertEqual(canonical("ReactJS"), "React")
        self.assertEqual(canonical("postgres"), "PostgreSQL")

    def test_special_characters(self):
        found = skills_in_text("Worked with C++, C#, .NET and Node.js")
        for s in ("C++", "C#", ".NET", "Node.js"):
            self.assertIn(s, found)

    def test_no_false_positives(self):
        found = skills_in_text("Net profit rose; we rest on weekends; 3rd sem student; less is more; Maya Gurung")
        self.assertNotIn(".NET", found)
        self.assertNotIn("REST APIs", found)
        self.assertNotIn("SEM", found)
        self.assertNotIn("3D Modelling", found)
        self.assertNotIn("CSS", found)

    def test_java_is_not_javascript(self):
        self.assertEqual(skills_in_text("Core Java developer"), ["Java"])

    def test_implication(self):
        self.assertEqual(implied_by({"Django"}).get("Python"), "Django")
        self.assertIn("SQL", implied_by({"PostgreSQL"}))

    def test_parse_skill_list_keeps_unknown(self):
        self.assertEqual(parse_skill_list("python, k8s; Odoo, Some Custom Tool"),
                         ["Python", "Kubernetes", "ERP", "Some Custom Tool"])


class TextTests(unittest.TestCase):
    def test_stemmer_consistent(self):
        self.assertEqual({light_stem(w) for w in ["optimize", "optimized", "optimizing", "optimization"]},
                         {"optimiz"})
        self.assertEqual(light_stem("analytics"), "analytics")

    def test_tokenize_drops_stopwords_and_keeps_phrases(self):
        toks = tokenize("Experience with Machine Learning and the C++ language")
        self.assertIn("machine_learning", toks)
        self.assertIn("cplusplus", toks)
        self.assertNotIn("the", toks)


class ExperienceTests(unittest.TestCase):
    def test_timeline_merges_overlaps(self):
        doc = split_sections("Experience\nDev, A  Jan 2020 - Dec 2021\nDev, B  Jun 2021 - Dec 2022\n")
        exp = parse_experience(doc)
        self.assertEqual(exp.method, "timeline")
        self.assertAlmostEqual(exp.years, 2.9, places=1)

    def test_bikram_sambat_years_converted(self):
        exp = parse_experience(split_sections("Experience\nOfficer, Bank  2075 - 2079\n"))
        self.assertTrue(exp.roles[0].bs_converted)
        self.assertEqual(exp.roles[0].start[0], 2018)

    def test_month_names_need_word_boundary(self):
        exp = parse_experience(split_sections("Experience\nDismay 2019 - 2020\n"))
        self.assertEqual(exp.roles[0].start, (2019, 1))

    def test_required_years_and_education(self):
        self.assertEqual(required_years("Minimum 3 years of experience"), 3)
        self.assertEqual(required_years("5+ years of hands-on experience with React"), 5)
        self.assertEqual(required_years("at least two years in sales"), 2)
        self.assertEqual(required_education("Bachelor's or Master's degree"), 4)


class ScoringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["ENABLE_SEMANTIC"] = "0"  # deterministic, fast; semantic path tested separately
        cls.job = analyze_job(load("jd_backend.txt"), "Senior Backend Developer (Python/Django)")
        cls.docs = {n: parse_resume(load(f"resume_{n}.txt")) for n in ("strong", "medium", "weak")}
        cls.stats = CorpusStats()
        for d in cls.docs.values():
            cls.stats.add(d.tokens)
        cls.results = {n: score_resume(cls.job, d, cls.stats) for n, d in cls.docs.items()}

    def test_job_analysis(self):
        self.assertEqual(self.job.must_have[:2], ["Python", "Django"])
        self.assertIn("Kubernetes", self.job.nice_to_have)
        self.assertEqual(self.job.min_years, 3)
        self.assertEqual(self.job.education_level, 4)

    def test_ranking_order(self):
        s = {n: r["score"] for n, r in self.results.items()}
        self.assertGreater(s["strong"], s["medium"])
        self.assertGreater(s["medium"], s["weak"])
        self.assertGreaterEqual(s["strong"], 70)
        self.assertLess(s["weak"], 35)

    def test_explanations_present(self):
        r = self.results["strong"]
        self.assertTrue(r["meets_all_must_haves"])
        self.assertTrue(all(m["evidence"] for m in r["must_have"]))
        self.assertAlmostEqual(sum(b["weight"] for b in r["breakdown"]), 100, delta=0.5)
        self.assertEqual(round(sum(b["points"] for b in r["breakdown"])), r["score"])

    def test_irrelevant_experience_not_fully_counted(self):
        exp = self.results["weak"]["experience"]
        self.assertEqual(exp["relevant_years"], 0)
        part = next(b for b in self.results["weak"]["breakdown"] if b["key"] == "experience")
        self.assertLess(part["score"], 1.0)

    def test_missing_must_haves_reported(self):
        gaps = " ".join(self.results["medium"]["gaps"])
        self.assertIn("Django", gaps)

    def test_weights_can_disable_component(self):
        r = score_resume(self.job, self.docs["strong"], self.stats, weights={"keywords": 0})
        self.assertNotIn("keywords", [b["key"] for b in r["breakdown"]])

    def test_scores_stable_across_batches(self):
        """Same corpus stats -> same score regardless of what else is in the batch."""
        a = score_resume(self.job, self.docs["medium"], self.stats)["score"]
        b = score_resume(self.job, self.docs["medium"], self.stats)["score"]
        self.assertEqual(a, b)


class QualityAndPrivacyTests(unittest.TestCase):
    def test_checks_flag_personal_details(self):
        res = resume_checks(parse_resume(load("resume_medium.txt")))
        personal = next(c for c in res["checks"] if c["key"] == "personal")
        self.assertEqual(personal["status"], "warn")
        self.assertTrue(0 <= res["score"] <= 100)

    def test_redaction(self):
        doc = parse_resume(load("resume_medium.txt"))
        out = redact(doc.text, doc.name)
        for secret in ("Ram", "Thapa", "ram.thapa@example.com", "9800000000", "Hindu", "1999-02-03"):
            self.assertNotIn(secret, out)
        self.assertIn("Laravel", out)


@unittest.skipUnless(os.environ.get("TEST_SEMANTIC") == "1", "set TEST_SEMANTIC=1 to run the embedding model test")
class SemanticTests(unittest.TestCase):
    def test_semantic_requirement_matching(self):
        os.environ["ENABLE_SEMANTIC"] = "1"
        job = analyze_job(load("jd_backend.txt"), "Senior Backend Developer")
        r = score_resume(job, parse_resume(load("resume_strong.txt")))
        self.assertEqual(r["requirements_method"], "semantic")
        best = max(r["requirements"], key=lambda q: q["score"])
        self.assertGreater(best["score"], 0.5)
