import re
import unicodedata

def normalize_text(text: str) -> str:
 
    t = unicodedata.normalize("NFKC", text)
    t = "".join(ch for ch in unicodedata.normalize("NFD", t) if not unicodedata.combining(ch))
    return t.lower()

#compound phrase preservation
PHRASE_MAP = {
    # Technology
    "c++": "cpp_language",
    "c#": "csharp_language",
    ".net": "dotnet_framework",
    "node.js": "nodejs",
    "machine learning": "machine_learning",
    "deep learning": "deep_learning",
    "computer vision": "computer_vision",
    "natural language processing": "natural_language_processing",
    "data science": "data_science",
    "data analysis": "data_analysis",
    "business intelligence": "business_intelligence",
    "cloud computing": "cloud_computing",
    "devops": "devops",
    "ci/cd": "cicd_pipeline",
    "ci-cd": "cicd_pipeline",
    "quality assurance": "quality_assurance",
    "test automation": "test_automation",
    "micro services": "microservices",
    "micro-services": "microservices",
    "rest api": "rest_api",
    "graph ql": "graphql",

    # Business / Finance / Ops / Marketing / HR / Healthcare / Supply Chain
    "project management": "project_management",
    "product management": "product_management",
    "agile methodology": "agile_methodology",
    "scrum master": "scrum_master",
    "stakeholder management": "stakeholder_management",
    "risk management": "risk_management",
    "supply chain": "supply_chain",
    "inventory management": "inventory_management",
    "customer service": "customer_service",
    "customer support": "customer_support",
    "digital marketing": "digital_marketing",
    "social media": "social_media",
    "search engine optimization": "seo",
    "content marketing": "content_marketing",
    "human resources": "human_resources",
    "talent acquisition": "talent_acquisition",
    "payroll management": "payroll_management",
    "financial analysis": "financial_analysis",
    "accounts payable": "accounts_payable",
    "accounts receivable": "accounts_receivable",
    "cost accounting": "cost_accounting",
    "market research": "market_research",
    "clinical research": "clinical_research",
    "public health": "public_health",
    "health care": "healthcare",
    "quality control": "quality_control",
    "process improvement": "process_improvement",
    "change management": "change_management",
    "time management": "time_management",
    "public speaking": "public_speaking",
}

def preserve_phrases(text: str) -> str:
    # Replace longer phrases first to avoid partial overlaps.
    phrases = sorted(PHRASE_MAP.keys(), key=len, reverse=True)
    t = text
    for p in phrases:
        
        t = re.sub(rf"(?i)\b{re.escape(p)}\b", PHRASE_MAP[p], t)
    return t


SYNONYM_MAP = {

    "developed": "build", "created": "build", "built": "build",
    "designed": "design", "implemented": "implement", "executed": "implement",
    "managed": "lead", "led": "lead", "supervised": "lead", "spearheaded": "lead",
    "coordinated": "collaborate", "collaborated": "collaborate",
    "analyzed": "analyze", "analysed": "analyze", "evaluated": "analyze",
    "assessed": "analyze", "investigated": "analyze",
    "deployed": "launch", "released": "launch", "rolled": "launch",
    "resolved": "solve", "fixed": "solve", "troubleshot": "solve",
    "optimized": "optimize", "improved": "improve", "enhanced": "improve",
    "achieved": "achieve", "accomplished": "achieve",
    "presented": "present", "delivered": "present", "demonstrated": "present",

    # Business/Finance
    "forecasted": "forecast", "budgeted": "budget", "audited": "audit",
    "reconciled": "reconcile", "negotiated": "negotiate",

    # Marketing/HR/Ops
    "recruited": "hire", "hired": "hire",
    "trained": "train", "mentored": "train",
    "monitored": "monitor", "tracked": "monitor",

    # Data/Research
    "modeled": "model", "modeled": "model", "researched": "research",
    "validated": "validate",

    # IT Specific
    "containerized": "containerize", "dockerized": "containerize",
}

STOP_WORDS = {
    # Core English
    'the','i','is','in','and','to','has','that','of','a','an','on','for','with',
    'it','as','this','by','be','are','was','were','at','from','or','but','not',
    'have','had','which','they','their','you','your','we','he','she','his','her',
    'them','our','out','can','will','shall','may','might','would','could','there',
    'here','then','than','so','if','because','while','during','over','under',
    'also','etc','eg','ie','such','per','via',

    # Resume filler / titles
    'experience','skills','responsible','proficient','knowledge','ability',
    'expertise','team','member','years','work','career','job','role','organization',
    'position','seeking','objective','summary','professional','dedicated',
    'motivated','hardworking','results','oriented','goal','driven','strong',
    'excellent','communication','interpersonal','detail','focused','resume','cv',
    'well','problem','solving','fast','paced','environment','adaptable','flexible',
    'multiple','tasks','effective','efficient','self','starter','dependable',
    'references','available','upon','request','apply','making','enthusiast',

    # Dates / units that rarely help similarity
    'january','february','march','april','may','june','july','august','september',
    'october','november','december','monday','tuesday','wednesday','thursday',
    'friday','saturday','sunday','am','pm','yr','yrs','year','years','month',
    'months','day','days'
}

def tokenize(text: str):

    allowed = set("abcdefghijklmnopqrstuvwxyz0123456789_")
    tokens, cur = [], []
    for ch in text:
        if ch in allowed:
            cur.append(ch)
        else:
            if cur:
                tokens.append("".join(cur))
                cur = []
    if cur:
        tokens.append("".join(cur))
    return tokens


EXCEPTIONS = {
    "men":"man","women":"woman","children":"child","mice":"mouse","geese":"goose",
    "feet":"foot","teeth":"tooth","ran":"run","went":"go","studies":"study",
    "studied":"study","led":"lead","wrote":"write","written":"write","built":"build",
    "made":"make","held":"hold","taught":"teach","understood":"understand",
    "performed":"perform","developed":"develop","analyzed":"analyze",
    "evaluated":"evaluate","managed":"manage","created":"create","designed":"design",
    "implemented":"implement","organized":"organize","collaborated":"collaborate",
    "conducted":"conduct","optimized":"optimize","presented":"present",
    "achieved":"achieve","deployed":"deploy","aspiring":"aspire",
    # business
    "forecasted":"forecast","budgeted":"budget","audited":"audit","reconciled":"reconcile",
    # marketing/hr
    "recruited":"hire","hired":"hire","trained":"train","mentored":"train",
    # data/research
    "validated":"validate","modelled":"model","modeled":"model",
    # it-specific
    "containerized":"containerize","dockerized":"containerize",
}

# words where removing trailing 's' is dangerous
PROTECT_PLURAL = {"css","aws","https","kpis","apis","cms","ops","sms"}

def lemmatize(word: str) -> str:
    if word in EXCEPTIONS:
        return EXCEPTIONS[word]

    # simple guards
    if word in PROTECT_PLURAL:
        return word

    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 5 and word.endswith("izing"):
        return word[:-5] + "ize"
    if len(word) > 4 and word.endswith("ing"):
        base = word[:-3]
        
        if len(base) >= 3 and base[-1] == base[-2]:
            base = base[:-1]
        return base
    if len(word) > 3 and word.endswith("ed"):
        base = word[:-2]
        if base.endswith("i"):  
            return word  
        return base
    if len(word) > 3 and word.endswith("es"):
        return word[:-2]
    if len(word) > 3 and word.endswith("s"):
        return word[:-1]

    return word


def normalize_synonyms(word: str) -> str:
    return SYNONYM_MAP.get(word, word)

#main pipeline
def preprocess_text(text: str) -> str:
    #
    text = normalize_text(text)

    text = preserve_phrases(text)

    text = re.sub(r"[^a-z0-9_\s]", " ", text)

    tokens = tokenize(text)

    out = []
    for w in tokens:
        if w in STOP_WORDS:
            continue
        w = lemmatize(w)
        w = normalize_synonyms(w)
        if w and w not in STOP_WORDS:
            out.append(w)

    return " ".join(out).strip()
