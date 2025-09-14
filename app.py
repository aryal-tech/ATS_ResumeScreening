from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
from flask import make_response
import os, hashlib
from tempfile import TemporaryDirectory

from core.extract import extract_text, extract_email, extract_section, extract_phone, boost_sections,RESUME_SECTION_WEIGHTS_DEFAULT
from core.preprocess import preprocess_text
from core.tf_idf import compute_tfidf
from core.similarity import cosine_similarity
from core.scoring import collect_jd_priority_terms, score_with_tfidf
from database.db_connect import (
    get_connection,
    insert_document,
    get_document_by_filename,
)

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "dev-secret-change-me")


def is_pdf_upload(file_storage) -> bool:
    if not file_storage:
        return False
    head = file_storage.stream.read(5) 
    file_storage.stream.seek(0)
    return bool(head) and head.startswith(b"%PDF")


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapper

def find_user_by_email(email: str):
    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(
            "SELECT id, company_name, email, password_hash FROM users WHERE email=%s",
            (email,)
        )
        return cur.fetchone()
    finally:
        conn.close()

def create_user(company_name: str, email: str, password: str):
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO users (company_name, email, password_hash) VALUES (%s, %s, %s)",
            (company_name, email, generate_password_hash(password))
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()

#routes
@app.route("/")
def home():
    last_results = session.get("last_results", [])
    is_logged_in = bool(session.get("user_id"))
    return render_template("home.html", is_logged_in=is_logged_in, last_results=last_results)

@app.route("/about")
def about():
    return render_template("about.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = find_user_by_email(email)
        if not user or not check_password_hash(user["password_hash"], password):
            flash("Invalid email or password", "error")
            return render_template("login.html"), 401
        session["user_id"] = user["id"]
        session["email"] = user["email"]
        session["company_name"] = user["company_name"]
        return redirect(url_for("home"))
    return render_template("login.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        company_name = request.form.get("company_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not company_name or not email or not password:
            flash("All fields are required", "error")
            resp = make_response(render_template("register.html"), 400)
            resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            resp.headers["Pragma"] = "no-cache"
            return resp
        EMAIL_RE = re.compile(
            r"^(?=.{1,254}$)(?=.{1,64}@)(?!.*\.\.)"
            r"[A-Za-z0-9._%+-]+@"
            r"(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+"
            r"[A-Za-z]{2,63}$"
            )
        if not EMAIL_RE.match(email):
            flash("Please enter a valid email address (e.g., name@domain.tld).", "error")
            resp = make_response(render_template("register.html"), 400)
            resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            resp.headers["Pragma"] = "no-cache"
            return resp
        import re
        if not re.match(r"^(?=.*[A-Z])(?=.*[^A-Za-z0-9]).{8,}$", password):
            flash("Password must be ≥8 chars and include an uppercase and a special character.", "error")
            resp = make_response(render_template("register.html"), 400)
            resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            resp.headers["Pragma"] = "no-cache"
            return resp

        if find_user_by_email(email):
            flash("Email already registered", "error")
            resp = make_response(render_template("register.html"), 400)
            resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            resp.headers["Pragma"] = "no-cache"
            return resp

        uid = create_user(company_name, email, password)
        session["user_id"] = uid
        session["email"] = email
        session["company_name"] = company_name
        return redirect(url_for("home"))

    resp = make_response(render_template("register.html"))
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    resp.headers["Pragma"] = "no-cache"
    return resp

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))

@app.route("/actual_calculation", methods=["GET"])
@login_required
def actual_calculation():
    return render_template("actual_calculation.html")

@app.route("/process", methods=["POST"])
@login_required
def process():
    """
    Per-run policy:
      - Detect duplicates only within THIS run.
      - Do not compute similarity for duplicates (display '—').
      - Block if the same PDF is uploaded as both JD and Resume.
      - Similarity is 0..1 (rounded to 2 decimals).
    """
    results, errors = [], []

    with TemporaryDirectory() as _:
       
        jd_file = request.files.get("jd_file")
        if not jd_file:
            flash("Job description file missing.", "error")
            return redirect(url_for("actual_calculation"))

        if not is_pdf_upload(jd_file):
            flash("Uploaded job description is not a valid PDF.", "error")
            return redirect(url_for("actual_calculation"))

        jd_bytes = jd_file.read()
        jd_file.stream.seek(0)
        jd_text = extract_text(jd_bytes)
        jd_cleaned = preprocess_text(jd_text)  
        insert_document("job_description.pdf", "job", jd_text, jd_cleaned)

        jd_tokens = jd_cleaned.split()
        jd_priority_terms = collect_jd_priority_terms(jd_text)
        jd_hash = hashlib.sha256(jd_text.encode("utf-8")).hexdigest()

        # resumes per run duplicacy
        resume_files = request.files.getlist("resume_files")
        if not resume_files:
            flash("Please upload at least one resume PDF.", "error")
            return redirect(url_for("actual_calculation"))

        seen_hashes_run = {}  
        uniques = []           

        for rf in resume_files:
            filename = (rf.filename or "Unknown").strip()

            if not is_pdf_upload(rf):
                errors.append(f"'{filename}' is not a valid PDF and was skipped.")
                continue

            file_bytes = rf.read()
            rf.stream.seek(0)

            raw_text = extract_text(file_bytes)

            #resume section weighting
            boosted_text = boost_sections(raw_text, weights=RESUME_SECTION_WEIGHTS_DEFAULT)
            cleaned_text = preprocess_text(boosted_text)

            raw_hash = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
            email = extract_email(raw_text)

            if raw_hash == jd_hash:
                errors.append(f"'{filename}' was skipped because it is the SAME PDF as the uploaded JD.")
                continue

            if raw_hash in seen_hashes_run:
                results.append({
                    "name": filename,
                    "email": email,
                    "duplicate": f"Duplicate of {seen_hashes_run[raw_hash]}",
                    "score": None,
                    "raw_hash": raw_hash,
                })
                continue

            seen_hashes_run[raw_hash] = filename
            insert_document(filename, "resume", raw_text, cleaned_text)

            results.append({
                "name": filename,
                "email": email,
                "duplicate": "—",
                "score": None,
                "raw_hash": raw_hash,
            })
            uniques.append({
                "filename": filename,
                "raw_hash": raw_hash,
                "tokens": cleaned_text.split(),
            })

        # in memory scoring for current run
        if uniques:
           resumes_tokens = [u["tokens"] for u in uniques]
           scores = score_with_tfidf(
                 jd_tokens=jd_tokens,
                 resumes_tokens=resumes_tokens,
                 jd_priority_terms=jd_priority_terms,
                 boost_factor=2.8,         
                 max_features=6000,
                 include_all_jd_terms=True,
                 sublinear_tf=True,
               )
           hash_to_score = {u["raw_hash"]: round(float(s), 2) for u, s in zip(uniques, scores)}
           for row in results:
                 if row.get("duplicate") == "—":
                  row["score"] = hash_to_score.get(row["raw_hash"])

        #ranking and duplicate resume at last
        def sort_key(r):
            is_dup_flag = 0 if r.get("score") is not None else 1
            score = r.get("score") if r.get("score") is not None else -1.0
            return (is_dup_flag, -score)

        results.sort(key=sort_key)

        for i, r in enumerate(results, start=1):
            r["sn"] = i
            r.pop("raw_hash", None)

        session["last_results"] = results
        session["last_errors"] = errors
        return redirect(url_for("results"))

@app.route("/results")
@login_required
def results():
    all_rows = session.get("last_results", [])
    total_count = len(all_rows)

    return render_template(
        "results.html",
        results=all_rows,                
        total_count=total_count,
        errors=session.get("last_errors", []),
    )


# for modal:resumes detials
@app.get("/api/resume_detail")
@login_required
def api_resume_detail():
    filename = (request.args.get("file") or "").strip()
    if not filename:
        return jsonify({"ok": False, "error": "Missing 'file' parameter"}), 400

    doc = get_document_by_filename(filename, "resume")
    if not doc:
        return jsonify({"ok": False, "error": "Resume not found"}), 404

    raw_text = doc["raw_text"] or ""
    return jsonify({
        "ok": True,
        "filename": filename,
        "email": extract_email(raw_text) or "",
        "phone": extract_phone(raw_text) or "",
        "text": raw_text
    })

if __name__ == "__main__":
    app.run(debug=True)
