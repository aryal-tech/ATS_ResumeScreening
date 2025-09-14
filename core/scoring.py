from typing import Iterable, List, Tuple, Dict, Set
from core.extract import extract_section
from core.preprocess import preprocess_text
from core.tf_idf import compute_tfidf
from core.similarity import cosine_similarity

# Shared JD headings
JD_HEADINGS_FOR_BOOST = [
    "Responsibilities", "Duties", "Role Overview",
    "Requirements", "Must-Have Skills", "Qualifications",
    "Preferred Skills", "Good to Have", "Bonus Points For",
    "Who You Are", "Ideal Candidate",
    "What We Offer", "Benefits", "Perks",
]

def collect_jd_priority_terms(jd_raw_text: str, headings: Iterable[str] = JD_HEADINGS_FOR_BOOST) -> Set[str]:
    picked = []
    for h in headings:
        sec = extract_section(jd_raw_text, h)
        if sec:
            picked.append(sec)
    if not picked:
        return set()
    priority_clean = preprocess_text("\n".join(picked))
    return set(priority_clean.split())

def score_with_tfidf(
    jd_tokens: List[str],
    resumes_tokens: List[List[str]],
    jd_priority_terms: Set[str],
    *,
    boost_factor: float = 2.8,
    max_features: int = 6000,
    include_all_jd_terms: bool = True,
    sublinear_tf: bool = True,
) -> List[float]:
    """
    Vectorize JD + resumes and return cosine scores (projected on JD terms).
    """
    all_docs = [jd_tokens] + resumes_tokens
    tfidf_vectors, vocab = compute_tfidf(
        all_docs,
        boost_terms=jd_priority_terms,
        boost_factor=boost_factor,
        max_features=max_features,
        include_all_jd_terms=include_all_jd_terms,
        sublinear_tf=sublinear_tf,
    )
    job_vec = tfidf_vectors[0]
    jd_terms_for_cosine = set(job_vec.keys())
    scores = [
        cosine_similarity(job_vec, tfidf_vectors[i+1], jd_terms_for_cosine)
        for i in range(len(resumes_tokens))
    ]
    return scores
