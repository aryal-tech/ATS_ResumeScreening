"""Glue between the database and the matching engine."""
from __future__ import annotations

import hashlib
import logging
from collections import OrderedDict

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from engine import (CorpusStats, ExtractionError, extract_text, job_requirement_vectors, parse_resume,
                    score_resume)
from engine.text import sniff_kind

from .models import Application, CorpusState, Job, Resume

log = logging.getLogger(__name__)
ALLOWED_EXTENSIONS = (".pdf", ".docx", ".txt")


def validate_upload(f) -> bytes:
    """Read and validate an uploaded resume; returns its bytes."""
    name = (f.name or "").lower()
    if not name.endswith(ALLOWED_EXTENSIONS):
        raise ValidationError(f"{f.name}: only PDF, DOCX or TXT files are accepted.")
    if f.size > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise ValidationError(f"{f.name}: file is larger than {settings.MAX_UPLOAD_MB} MB.")
    data = f.read()
    f.seek(0)
    try:
        sniff_kind(data, name)
    except ExtractionError as exc:
        raise ValidationError(f"{f.name}: {exc}") from exc
    return data


def store_resume(f, *, owner=None, organization=None, extract=True) -> Resume:
    data = validate_upload(f)
    resume = Resume(owner=owner, organization=organization, original_name=(f.name or "resume")[:255],
                    sha256=hashlib.sha256(data).hexdigest(), size=len(data))
    resume.file.save(f.name or "resume.pdf", f, save=False)
    if extract:
        _extract_into(resume, data)
    resume.save()
    return resume


def _extract_into(resume: Resume, data: bytes) -> None:
    try:
        resume.text = extract_text(data, resume.original_name)
        resume.profile = parse_resume(resume.text).profile_dict()
        resume.parse_error = ""
    except ExtractionError as exc:
        resume.parse_error = str(exc)[:255]


def ensure_text(resume: Resume) -> None:
    if resume.text or resume.parse_error:
        return
    with resume.file.open("rb") as fh:
        data = fh.read()
    _extract_into(resume, data)
    resume.save(update_fields=["text", "profile", "parse_error"])


# ---------------------------------------------------------------------------
# Corpus statistics (stable BM25 IDF)
# ---------------------------------------------------------------------------

def corpus_stats() -> CorpusStats:
    row = CorpusState.objects.first()
    return CorpusStats.from_dict(row.data if row else None)


def add_to_corpus(tokens: list[str]) -> None:
    with transaction.atomic():
        row = CorpusState.objects.select_for_update().first()
        if row is None:
            row = CorpusState.objects.create(data={})
        stats = CorpusStats.from_dict(row.data)
        stats.add(tokens)
        row.data = stats.to_dict()
        row.save(update_fields=["data", "updated_at"])


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------

_JOB_CACHE: OrderedDict = OrderedDict()
_JOB_CACHE_SIZE = 64


def job_engine_inputs(job: Job):
    """Job description analysis and requirement embeddings, cached per job version."""
    key = (job.pk, job.updated_at.timestamp() if job.updated_at else 0)
    if key in _JOB_CACHE:
        _JOB_CACHE.move_to_end(key)
        return _JOB_CACHE[key]
    doc = job.job_doc()
    value = (doc, job_requirement_vectors(doc))
    _JOB_CACHE[key] = value
    while len(_JOB_CACHE) > _JOB_CACHE_SIZE:
        _JOB_CACHE.popitem(last=False)
    return value


def score_application(app: Application, *, count_in_corpus: bool = True) -> Application:
    app.status = Application.PROCESSING
    app.save(update_fields=["status", "updated_at"])
    try:
        ensure_text(app.resume)
        if app.resume.parse_error:
            raise ExtractionError(app.resume.parse_error)
        resume_doc = parse_resume(app.resume.text)
        if count_in_corpus and not app.scored_at:
            add_to_corpus(resume_doc.tokens)
        job_doc, vectors = job_engine_inputs(app.job)
        result = score_resume(job_doc, resume_doc, corpus_stats(), app.job.weights or None, job_vectors=vectors)
        app.result = result
        app.score = result["score"]
        app.status = Application.DONE
        app.error = ""
        app.scored_at = timezone.now()
        if not app.email:
            app.email = resume_doc.email[:254]
        if not app.phone:
            app.phone = resume_doc.phone[:32]
        if not app.name and resume_doc.name:
            app.name = resume_doc.name[:150]
    except ExtractionError as exc:
        app.status, app.error, app.score = Application.FAILED, str(exc)[:255], None
    except Exception:  # pragma: no cover - logged, surfaced to the user as a failure
        log.exception("Scoring failed for application %s", app.pk)
        app.status, app.error, app.score = Application.FAILED, "Could not analyse this resume.", None
    app.save()
    return app


def preview_match(job: Job, resume_text: str) -> dict:
    """Score a resume against a job without saving anything (candidate 'check my match')."""
    job_doc, vectors = job_engine_inputs(job)
    return score_resume(job_doc, parse_resume(resume_text), corpus_stats(), job.weights or None,
                        job_vectors=vectors)
