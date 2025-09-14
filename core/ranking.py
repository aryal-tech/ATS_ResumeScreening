from database.db_connect import get_connection
from core.scoring import collect_jd_priority_terms, score_with_tfidf

def fetch_docs_for_ranking():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT raw_text, cleaned_text FROM documents WHERE type='job' ORDER BY id DESC LIMIT 1")
    row = cur.fetchone()
    if not row:
        cur.close(); conn.close()
        raise Exception("No job description found.")
    jd_raw_text, jd_cleaned_text = row[0], row[1]
    jd_tokens = jd_cleaned_text.split()

    cur.execute("SELECT file_name, cleaned_text FROM documents WHERE type='resume'")
    resumes = cur.fetchall()
    resume_filenames = [fn for fn, _ in resumes]
    resumes_tokens = [txt.split() for _, txt in resumes]

    cur.close(); conn.close()
    return jd_raw_text, jd_tokens, resume_filenames, resumes_tokens

def rank_resumes(min_score_threshold: float = 0.0):
    jd_raw_text, jd_tokens, resume_filenames, resumes_tokens = fetch_docs_for_ranking()
    jd_priority_terms = collect_jd_priority_terms(jd_raw_text)

    scores = score_with_tfidf(
        jd_tokens=jd_tokens,
        resumes_tokens=resumes_tokens,
        jd_priority_terms=jd_priority_terms,
        boost_factor=2.8,
        max_features=6000,
        include_all_jd_terms=True,
        sublinear_tf=True,
    )

    scored = [(fn, round(float(s), 2)) for fn, s in zip(resume_filenames, scores) if s >= min_score_threshold]
    scored.sort(key=lambda x: x[1], reverse=True)
    return scored
