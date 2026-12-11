"""UnrealIQ Hire matching engine.

Hybrid and explainable: skill ontology + BM25 + local semantic embeddings + experience
timeline + education. Runs on CPU with no paid AI API. No Django imports.
"""
from .documents import JobDoc, ResumeDoc, analyze_job, job_suggestions, parse_resume, redact
from .lexical import CorpusStats
from .quality import resume_checks
from .scorer import DEFAULT_WEIGHTS, ENGINE_VERSION, LABELS, job_requirement_vectors, score_resume
from .skills import parse_skill_list
from .text import ExtractionError, extract_text

__all__ = [
    "CorpusStats", "DEFAULT_WEIGHTS", "ENGINE_VERSION", "ExtractionError", "JobDoc", "LABELS", "ResumeDoc",
    "analyze_job", "extract_text", "job_requirement_vectors", "job_suggestions", "parse_resume",
    "parse_skill_list", "redact", "resume_checks", "score_resume",
]
