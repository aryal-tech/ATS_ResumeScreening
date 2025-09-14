import re
import unicodedata
from io import BytesIO
from pypdf import PdfReader

def normalize_unicode(text: str) -> str:
    """
    Normalize Unicode (NFKC + strip accents), unify dashes, and tidy whitespace/newlines.
    """
    t = unicodedata.normalize("NFKC", text)
    t = "".join(ch for ch in unicodedata.normalize("NFD", t) if not unicodedata.combining(ch))
    t = t.replace("–", "-").replace("—", "-")
    t = re.sub(r"[ \t\r\f\v]+", " ", t)     # collapse inline spaces/tabs
    t = re.sub(r"\s*\n\s*", "\n", t)        # trim around newlines
    t = re.sub(r"\n{3,}", "\n\n", t)        # cap consecutive blank lines
    return t.strip()

def extract_text(file_bytes: bytes) -> str:
    """
    Extract text from PDF bytes (no OCR), then normalize.
    """
    reader = PdfReader(BytesIO(file_bytes))
    parts = []
    for page in reader.pages:
        page_text = page.extract_text() or ""
        parts.append(page_text)
    return normalize_unicode("\n".join(parts))

#for section detection
SECTION_ALIASES = {
    "skills": [
        r"skills", r"technical skills", r"core skills", r"key skills",
        r"competencies", r"core competencies", r"tools & technologies"
    ],
    "experience": [
        r"experience", r"work experience", r"professional experience",
        r"employment history", r"work history"
    ],
    "education": [
        r"education", r"academic background", r"qualifications"
    ],
    "projects": [
        r"projects", r"academic projects", r"personal projects"
    ],
    "certifications": [
        r"certifications", r"licenses", r"courses", r"training"
    ],
    "achievements": [
        r"achievements", r"awards", r"accomplishments", r"honors"
    ],
    "summary": [
        r"summary", r"professional summary", r"profile", r"objective"
    ],
}

def _heading_regex(aliases):
    """
    Build a tolerant heading detector for the provided aliases (case-insensitive, multiline).
    Accepts optional bullets and a trailing colon on the heading line.
    """

    headings = r"(?:{})(?:\s*:)?\s*$".format("|".join(aliases))
    return re.compile(rf"(?im)^[\-\*•\u2022]?\s*(?:{headings})")

def _next_heading_span(text: str, start_idx: int):
    """
    Find the next heading-like line after start_idx to bound the current section.
    If none found, return end-of-text.
    """
    heading_like = re.compile(r"(?m)^(?=.{2,60}$)[A-Za-z][^\n]*\n")
    m = heading_like.search(text, pos=start_idx)
    if m:
        return m.start(), m.start()
    return len(text), len(text)

def extract_section(text: str, section_key: str) -> str:
    """
    Extract content under a logical section using aliases.
    Returns the section block WITHOUT the heading line; empty string if not found.
    """
    aliases = [re.escape(a) for a in SECTION_ALIASES.get(section_key.lower(), [section_key])]
    hrgx = _heading_regex(aliases)
    m = hrgx.search(text)
    if not m:
        return ""
 
    after_heading = text.find("\n", m.end())
    if after_heading == -1:
        return ""

    next_start, _ = _next_heading_span(text, after_heading + 1)
    block = text[after_heading + 1:next_start].strip()
    return block

def extract_any_of(text: str, names_or_aliases) -> str:
    """
    Try multiple keys/aliases in order; return the first found section block.
    """
    for name in names_or_aliases:
        block = extract_section(text, name)
        if block:
            return block
    return ""

RESUME_SECTION_WEIGHTS_DEFAULT = {"skills": 2, "experience": 2, "projects": 1.5}

def boost_sections(text: str, weights=None) -> str:
    """
    Append weighted copies of selected sections to emphasize them for similarity scoring.
    """
    if weights is None:
        weights = RESUME_SECTION_WEIGHTS_DEFAULT
    chunks = [text]
    for key, w in weights.items():
        if w <= 0:
            continue
        sec = extract_section(text, key)
        if sec:
            chunks.append((" " + sec) * int(w))
    return " ".join(chunks).strip()

#email and phone extraction
def extract_email(text: str) -> str:
    """
    Return the first email address found, or empty string.
    """
    pattern = r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+"
    m = re.search(pattern, text)
    return m.group(0).strip() if m else ""

def extract_phone(text: str) -> str:
    """
    Heuristic phone extraction (no external libs):
      - Accept digits/spaces/()+- sequences.
      - Require at least 10 digits after stripping non-digits.
      - Prefer numbers starting with '+' (likely E.164).
    Returns first plausible candidate, or empty string.
    """
    t = text.replace("–", "-").replace("—", "-")
    candidate_rgx = re.compile(r"(\+?\d[\d\s().\-]{7,}\d)")
    best = ""
    for m in candidate_rgx.finditer(t):
        s = m.group(1).strip()
        digits = re.sub(r"\D", "", s)
        if len(digits) >= 10:
            best = s
            if s.startswith("+"):
                break
    return best

def cleaned_text_for_scoring(file_bytes: bytes, weights=None) -> dict:

    raw = extract_text(file_bytes)
    boosted = boost_sections(raw, weights=weights)
    return {
        "raw_text": raw,
        "boosted_text": boosted,
        "email": extract_email(raw),
        "phone": extract_phone(raw),
    }
