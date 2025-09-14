# core/similarity.py
import math
from typing import Dict, Iterable, Optional

def cosine_similarity(
    vec1: Dict[str, float],
    vec2: Dict[str, float],
    focus_terms: Optional[Iterable[str]] = None
) -> float:

    if focus_terms is None:
        focus_terms = set(vec1.keys()) | set(vec2.keys())

    dot = 0.0
    n1 = 0.0
    n2 = 0.0
    for t in focus_terms:
        v1 = vec1.get(t, 0.0)
        v2 = vec2.get(t, 0.0)
        dot += v1 * v2
        n1 += v1 * v1
        n2 += v2 * v2

    if n1 == 0.0 or n2 == 0.0:
        return 0.0
    return dot / (math.sqrt(n1) * math.sqrt(n2))
