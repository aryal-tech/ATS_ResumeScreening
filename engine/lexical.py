"""BM25 keyword relevance with platform-wide (stable) document frequencies.

The old system recomputed IDF per upload batch, so the same resume scored differently in
different batches. Here IDF comes from CorpusStats, which the application keeps across all
documents it has parsed, so a resume's keyword score is the same in every run.
"""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field

K1 = 1.2
B = 0.75
MAX_QUERY_TERMS = 60


@dataclass
class CorpusStats:
    n_docs: int = 0
    total_len: int = 0
    df: dict[str, int] = field(default_factory=dict)

    @property
    def avgdl(self) -> float:
        return self.total_len / self.n_docs if self.n_docs else 400.0

    def idf(self, term: str) -> float:
        n = self.n_docs
        d = self.df.get(term, 0)
        # BM25+ style smoothing keeps IDF positive for very common terms.
        return math.log(1 + (n - d + 0.5) / (d + 0.5)) if n else 1.0

    def add(self, tokens: list[str]) -> None:
        self.n_docs += 1
        self.total_len += len(tokens)
        for t in set(tokens):
            self.df[t] = self.df.get(t, 0) + 1

    def to_dict(self) -> dict:
        return {"n_docs": self.n_docs, "total_len": self.total_len, "df": self.df}

    @classmethod
    def from_dict(cls, data: dict | None) -> "CorpusStats":
        data = data or {}
        return cls(int(data.get("n_docs", 0)), int(data.get("total_len", 0)), dict(data.get("df", {})))


@dataclass
class LexicalResult:
    score: float  # 0..1
    matched: list[tuple[str, float]]
    missing: list[tuple[str, float]]


def query_terms(jd_tokens: list[str], stats: CorpusStats) -> dict[str, float]:
    """Pick the most informative JD terms; weight = idf * (1 + log tf)."""
    tf = Counter(jd_tokens)
    weighted = {t: stats.idf(t) * (1 + math.log(c)) for t, c in tf.items() if len(t) > 2}
    top = sorted(weighted.items(), key=lambda kv: kv[1], reverse=True)[:MAX_QUERY_TERMS]
    return dict(top)


def bm25_coverage(query: dict[str, float], doc_tokens: list[str], stats: CorpusStats) -> LexicalResult:
    """Normalised BM25: sum of saturated term matches divided by the ideal (all terms present)."""
    if not query:
        return LexicalResult(0.0, [], [])
    tf = Counter(doc_tokens)
    dl = len(doc_tokens) or 1
    norm = K1 * (1 - B + B * dl / stats.avgdl)
    got, ideal = 0.0, 0.0
    matched, missing = [], []
    for term, w in query.items():
        ideal += w
        f = tf.get(term, 0)
        if f:
            sat = f * (K1 + 1) / (f + norm) / (K1 + 1)
            got += w * min(1.0, sat * 1.6)  # one or two clear mentions ~ full credit
            matched.append((term, w))
        else:
            missing.append((term, w))
    score = got / ideal if ideal else 0.0
    return LexicalResult(min(1.0, score), matched, missing)
