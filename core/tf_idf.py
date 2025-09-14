# core/tf_idf.py
import math
from collections import Counter

def compute_tf(tokens, sublinear=True):

    counts = Counter(tokens)
    if not counts:
        return {}

    if sublinear:
        tf = {t: 1.0 + math.log(c) for t, c in counts.items()}
        # L1 normalize (sum to 1) so doc length differences don't swamp cosine
        total = sum(tf.values())
        return {t: v / total for t, v in tf.items()} if total else tf

    total_terms = len(tokens)
    return {t: c / total_terms for t, c in counts.items()} if total_terms else {}

def compute_idf(all_docs):
    """
    Smooth IDF: log((N + 1) / (df + 1)) + 1
    """
    N = len(all_docs)
    df = Counter()
    for doc in all_docs:
        for t in set(doc):
            df[t] += 1

    idf = {t: math.log((N + 1) / (df[t] + 1)) + 1.0 for t in df}
    return idf

def compute_tfidf(
    all_docs,
    boost_terms=None,
    boost_factor=2.0,
    max_features=6000,
    include_all_jd_terms=True,
    sublinear_tf=True,
):
    jd_terms = set(all_docs[0]) if all_docs else set()
    idf = compute_idf(all_docs)

    tfidf_vectors = []
    global_scores = Counter()

    for i, doc in enumerate(all_docs):
        tf = compute_tf(doc, sublinear=sublinear_tf)
        vec = {}
        for term, tf_val in tf.items():
            w = tf_val * idf.get(term, 0.0)

            # Boost JD-selected terms only in RESUMES (i != 0)
            if boost_terms and i != 0 and term in boost_terms:
                w *= boost_factor

            vec[term] = w
            global_scores[term] += w

        tfidf_vectors.append(vec)


    # Always keep JD terms and boost_terms so cosine aligns with the JD.
    keep = set(term for term, _ in global_scores.most_common(max_features))
    if include_all_jd_terms:
        keep |= jd_terms
        if boost_terms:
            keep |= set(boost_terms)

    # Filter vectors to kept vocab
    filtered = []
    for vec in tfidf_vectors:
        filtered.append({t: s for t, s in vec.items() if t in keep})

    return filtered, keep
