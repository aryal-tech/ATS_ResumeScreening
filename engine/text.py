"""Text extraction, normalisation and tokenisation.

Pure Python: no Django imports, so the engine can be tested and reused on its own.
"""
from __future__ import annotations

import re
import unicodedata
from io import BytesIO

MAX_EXTRACT_CHARS = 200_000


class ExtractionError(ValueError):
    """Raised when a document cannot be read."""


def sniff_kind(data: bytes, filename: str = "") -> str:
    """Return 'pdf', 'docx' or 'txt' from magic bytes (the extension is only a hint)."""
    head = data[:8]
    if head.startswith(b"%PDF"):
        return "pdf"
    if head.startswith(b"PK\x03\x04") and filename.lower().endswith(".docx"):
        return "docx"
    if head.startswith(b"PK\x03\x04"):
        # Zip without a .docx name: still try docx, the parser validates it.
        return "docx"
    if filename.lower().endswith(".txt"):
        return "txt"
    raise ExtractionError("Unsupported file type. Upload a PDF, DOCX or TXT file.")


def _extract_pdf(data: bytes) -> str:
    from pypdf import PdfReader

    try:
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception as exc:  # pragma: no cover - depends on file
                raise ExtractionError("This PDF is password protected.") from exc
        parts = []
        for page in reader.pages[:30]:
            parts.append(page.extract_text() or "")
        return "\n".join(parts)
    except ExtractionError:
        raise
    except Exception as exc:
        raise ExtractionError("Could not read this PDF. It may be damaged.") from exc


def _extract_docx(data: bytes) -> str:
    try:
        import docx  # python-docx

        document = docx.Document(BytesIO(data))
        lines = [p.text for p in document.paragraphs]
        for table in document.tables:
            for row in table.rows:
                lines.append(" | ".join(cell.text for cell in row.cells))
        return "\n".join(lines)
    except Exception as exc:
        raise ExtractionError("Could not read this DOCX file.") from exc


def extract_text(data: bytes, filename: str = "") -> str:
    kind = sniff_kind(data, filename)
    if kind == "pdf":
        raw = _extract_pdf(data)
    elif kind == "docx":
        raw = _extract_docx(data)
    else:
        raw = data.decode("utf-8", errors="ignore")
    return normalize_document(raw)[:MAX_EXTRACT_CHARS]


_BULLETS = "•●▪■◦○◆◇►▶➢➤✓✔∙·*"


def normalize_document(text: str) -> str:
    """Unicode-normalise, unify dashes/bullets and tidy whitespace while keeping lines."""
    t = unicodedata.normalize("NFKC", text or "")
    t = t.replace(" ", " ").replace("​", "")
    t = re.sub(r"[‐-―−]", "-", t)
    t = re.sub(r"[‘’]", "'", t)
    t = re.sub(r"[“”]", '"', t)
    t = re.sub(rf"(?m)^[ \t]*[{re.escape(_BULLETS)}]\s*", "- ", t)
    t = re.sub(rf"[{re.escape(_BULLETS)}]", " - ", t)
    t = re.sub(r"[ \t\r\f\v]+", " ", t)
    t = re.sub(r" *\n *", "\n", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def fold(text: str) -> str:
    """Lower-case and strip accents: the form used for matching."""
    t = unicodedata.normalize("NFKD", text)
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    return t.lower()


# ---------------------------------------------------------------------------
# Tokenisation for lexical scoring (BM25) and fallback overlap.
# ---------------------------------------------------------------------------

PHRASES = {
    "c++": "cplusplus", "c#": "csharp", ".net": "dotnet", "node.js": "nodejs",
    "vue.js": "vuejs", "react.js": "react", "next.js": "nextjs", "ci/cd": "cicd",
    "machine learning": "machine_learning", "deep learning": "deep_learning",
    "data science": "data_science", "computer vision": "computer_vision",
    "natural language processing": "nlp", "project management": "project_management",
    "supply chain": "supply_chain", "customer service": "customer_service",
    "digital marketing": "digital_marketing", "social media": "social_media",
    "human resources": "human_resources", "financial analysis": "financial_analysis",
    "accounts payable": "accounts_payable", "accounts receivable": "accounts_receivable",
    "quality assurance": "quality_assurance", "rest api": "rest_api",
    "business development": "business_development", "power bi": "power_bi",
}
_PHRASE_RE = re.compile(
    "|".join(rf"(?<![a-z0-9]){re.escape(p)}(?![a-z0-9])" for p in sorted(PHRASES, key=len, reverse=True))
)

STOP_WORDS = frozenset("""
a about above after again against all also am an and any are as at be because been before being below
between both but by can could did do does doing down during each etc eg few for from further had has
have having he her here hers him his how i ie if in into is it its itself just me more most my no nor
not now of off on once only or other our ours out over own per same she should so some such than that
the their theirs them then there these they this those through to too under until up upon us very via
was we were what when where which while who whom why will with within without would you your yours
shall may might must etc
resume cv curriculum vitae page name email phone mobile address contact linkedin github
experience experiences skill skills responsible responsibility responsibilities ability able knowledge
work worked working job role roles position team teams member members company organization candidate
candidates requirement requirements required preferred plus strong excellent good great well year years
month months day days include including includes looking seeking join opportunity apply new using use
used based level high etc various related relevant field fields area areas minimum least
january february march april june july august september october november december present current
jan feb mar apr jun jul aug sep sept oct nov dec
""".split())

_KEEP_S = frozenset({"aws", "css", "sass", "less", "kubernetes", "jenkins", "pandas", "analytics",
                     "statistics", "economics", "mathematics", "physics", "sales", "news", "ads",
                     "apis", "ios", "macos", "redis", "express", "tableau", "series", "class"})


def light_stem(word: str) -> str:
    """Conservative English stemmer: plurals and common verb endings only."""
    if len(word) <= 3 or word in _KEEP_S or "_" in word:
        return word
    w = _stem_suffix(word)
    # Drop a final silent "e" so optimize/optimized/optimizing all meet at "optimiz".
    if len(w) > 4 and w.endswith("e") and not w.endswith(("ee", "ue")):
        w = w[:-1]
    return w


def _stem_suffix(word: str) -> str:
    for suffix, repl in (("izations", "iz"), ("ization", "iz"), ("isation", "iz"), ("ations", "at"),
                         ("ation", "at"), ("ise", "iz"), ("ised", "iz"), ("ising", "iz")):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)] + repl
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith(("sses", "ches", "shes", "xes")):
        return word[:-2]
    if word.endswith("s") and not word.endswith(("ss", "us", "is", "os")):
        return word[:-1]
    if word.endswith("ing") and len(word) > 5:
        base = word[:-3]
        if len(base) > 2 and base[-1] == base[-2] and base[-1] not in "lsz":
            base = base[:-1]
        return base
    if word.endswith("ied") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("ed") and len(word) > 4:
        base = word[:-2]
        if len(base) > 2 and base[-1] == base[-2] and base[-1] not in "lsz":
            base = base[:-1]
        return base
    return word


_TOKEN_RE = re.compile(r"[a-z][a-z0-9_]+|[0-9]+[a-z]+[a-z0-9]*")


def tokenize(text: str, *, stem: bool = True) -> list[str]:
    t = fold(text)
    t = _PHRASE_RE.sub(lambda m: f" {PHRASES[m.group(0)]} ", t)
    out = []
    for tok in _TOKEN_RE.findall(t):
        if tok in STOP_WORDS or len(tok) < 2:
            continue
        tok = light_stem(tok) if stem else tok
        if tok not in STOP_WORDS:
            out.append(tok)
    return out


def word_count(text: str) -> int:
    return len(re.findall(r"\w+", text or ""))
