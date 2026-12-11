"""Requirement-level semantic matching with a local embedding model (no paid API).

Each job requirement line is matched to the most similar chunk of the resume, so the
explanation can say *which* part of the resume satisfies *which* requirement.

Model: BAAI/bge-small-en-v1.5 through fastembed (ONNX, CPU, ~130 MB, MIT licensed).
If fastembed or the model is unavailable, a token-overlap fallback with skill
canonicalisation is used and the result says so.
"""
from __future__ import annotations

import logging
import os
import re
import threading
from dataclasses import dataclass

from .experience import required_education, required_years
from .skills import skills_in_text
from .text import tokenize

log = logging.getLogger(__name__)

MODEL_NAME = os.environ.get("EMBED_MODEL", "BAAI/bge-small-en-v1.5")
# Cosine similarities from bge-small sit roughly in [0.45, 0.95]; rescale to 0..1.
SIM_FLOOR = 0.58
SIM_CEIL = 0.84
MAX_CHUNKS = 120
MAX_REQUIREMENTS = 30

_lock = threading.Lock()
_model = None
_model_failed = False


def semantic_enabled() -> bool:
    return os.environ.get("ENABLE_SEMANTIC", "1").lower() not in ("0", "false", "no")


def get_model():
    """Load the embedding model once per process. Returns None if unavailable."""
    global _model, _model_failed
    if _model is not None or _model_failed or not semantic_enabled():
        return _model
    with _lock:
        if _model is None and not _model_failed:
            try:
                from fastembed import TextEmbedding

                _model = TextEmbedding(MODEL_NAME, cache_dir=os.environ.get("MODEL_CACHE_DIR", ".models"))
            except Exception:  # pragma: no cover - depends on environment
                log.exception("Embedding model unavailable; falling back to lexical requirement matching")
                _model_failed = True
    return _model


def embed(texts: list[str]):
    model = get_model()
    if model is None or not texts:
        return None
    import numpy as np

    vecs = np.array(list(model.embed(texts)), dtype="float32")
    norms = np.linalg.norm(vecs, axis=1, keepdims=True)
    norms[norms == 0] = 1
    return vecs / norms


def chunk_resume(lines: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Group resume lines into chunks of at least ~8 words, never across sections."""
    chunks: list[tuple[str, str]] = []
    buf, buf_section = [], None
    for text, section in lines:
        if section in ("personal", "header"):
            continue
        if buf and (section != buf_section or text.startswith("- ") or sum(len(b.split()) for b in buf) >= 30):
            joined = " ".join(buf)
            if len(joined.split()) >= 3:
                chunks.append((joined, buf_section))
            buf = []
        buf.append(text.lstrip("- ").strip())
        buf_section = section
    if buf:
        joined = " ".join(buf)
        if len(joined.split()) >= 3:
            chunks.append((joined, buf_section))
    # Merge very short chunks into their neighbour within the same section.
    merged: list[tuple[str, str]] = []
    for text, section in chunks:
        if merged and merged[-1][1] == section and len(merged[-1][0].split()) < 8:
            merged[-1] = (merged[-1][0] + " " + text, section)
        else:
            merged.append((text, section))
    return merged[:MAX_CHUNKS]


@dataclass
class RequirementMatch:
    text: str
    kind: str  # must / nice / resp
    score: float  # 0..1
    evidence: str
    evidence_section: str

    def as_dict(self) -> dict:
        return {"text": self.text, "kind": self.kind, "score": round(self.score, 3),
                "evidence": self.evidence, "section": self.evidence_section}


def _rescale(sim: float) -> float:
    return max(0.0, min(1.0, (sim - SIM_FLOOR) / (SIM_CEIL - SIM_FLOOR)))


def _overlap_score(req: str, chunk: str) -> float:
    req_t = set(tokenize(req)) | {s.lower() for s in skills_in_text(req)}
    if not req_t:
        return 0.0
    chunk_t = set(tokenize(chunk)) | {s.lower() for s in skills_in_text(chunk)}
    return len(req_t & chunk_t) / len(req_t)


def match_requirements(requirements: list[tuple[str, str]], chunks: list[tuple[str, str]],
                       req_vectors=None, chunk_vectors=None) -> tuple[list[RequirementMatch], str]:
    """Return (matches, method) where method is 'semantic' or 'overlap'."""
    requirements = requirements[:MAX_REQUIREMENTS]
    if not requirements or not chunks:
        return [], "none"
    if req_vectors is None:
        req_vectors = embed([r for r, _ in requirements])
    if req_vectors is not None and chunk_vectors is None:
        chunk_vectors = embed([c for c, _ in chunks])
    out = []
    if req_vectors is not None and chunk_vectors is not None:
        sims = req_vectors @ chunk_vectors.T
        for i, (req, kind) in enumerate(requirements):
            j = int(sims[i].argmax())
            out.append(RequirementMatch(req, kind, _rescale(float(sims[i, j])), chunks[j][0][:220], chunks[j][1]))
        return out, "semantic"
    for req, kind in requirements:
        best, best_j = 0.0, 0
        for j, (chunk, _section) in enumerate(chunks):
            s = _overlap_score(req, chunk)
            if s > best:
                best, best_j = s, j
        out.append(RequirementMatch(req, kind, min(1.0, best * 1.25), chunks[best_j][0][:220], chunks[best_j][1]))
    return out, "overlap"


_REQ_MIN_WORDS = 4


def requirement_lines(lines: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Pick JD lines that state a requirement or responsibility."""
    reqs = []
    for text, kind in lines:
        if kind not in ("must", "nice", "resp"):
            continue
        clean = re.sub(r"^[-*\d.)\s]+", "", text).strip()
        if len(clean.split()) < _REQ_MIN_WORDS or len(clean) > 400:
            continue
        if required_years(clean) or required_education(clean):
            continue  # handled by the experience and education components
        reqs.append((clean, kind))
    return reqs
