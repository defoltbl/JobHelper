"""Which skills a job posting asks for, and which of them your CV backs up.

No model call: the posting and the master CV are searched for a fixed list of
skills, tools and spoken languages. The list covers software first (it grew
there) and the most telling terms of other professions; an ordinary word that
any posting may use ("compliance", "onboarding") is left out on purpose. The result explains a match score in
the job detail view. It is only ever shown - nothing here is added to a CV.
"""
from __future__ import annotations

import functools
import re

SPOKEN = ("English", "Czech", "German", "French")          # spoken languages: a skill of another kind than a tool

# canonical name -> spellings to look for (the canonical name is always included)
VOCABULARY: dict[str, list[str]] = {
    # languages
    "Python": [], "Java": [], "Kotlin": [], "JavaScript": ["JS"], "TypeScript": ["TS"],
    "C#": ["C sharp", "csharp"], "C++": ["cpp"], "C": [], "Go": ["Golang"], "Rust": [], "PHP": [],
    "Ruby": [], "Swift": [], "Scala": [], "R": [], "Bash": ["shell scripting", "shell script"],
    "PowerShell": [], "SQL": [], "HTML": [], "CSS": [],
    # frameworks / libraries
    "FastAPI": [], "Django": [], "Flask": [], "Spring": ["Spring Boot"], ".NET": ["dotnet", "ASP.NET"],
    "Node.js": ["NodeJS", "Node"], "React": ["React.js", "ReactJS"], "Angular": [], "Vue": ["Vue.js"],
    "Next.js": [], "Express": ["Express.js"], "Android": [], "Jetpack Compose": [], "iOS": [],
    "Pandas": [], "NumPy": [], "PyTorch": [], "TensorFlow": [], "scikit-learn": ["sklearn"],
    "LangChain": [], "Hugging Face": ["HuggingFace"], "Selenium": [], "Playwright": [], "Cypress": [],
    "pytest": [], "JUnit": [],
    # AI
    "LLM": ["LLMs", "large language model", "large language models"],
    "RAG": ["retrieval-augmented", "retrieval augmented"], "NLP": [], "Machine Learning": ["ML"],
    "Deep Learning": [], "Computer Vision": [], "Prompt Engineering": [], "OpenAI": [],
    # data
    "PostgreSQL": ["Postgres"], "MySQL": [], "SQLite": [], "MongoDB": [], "Redis": [], "Oracle": [],
    "SQL Server": ["MSSQL"], "Elasticsearch": [], "Kafka": [], "RabbitMQ": [], "Spark": [], "Airflow": [],
    "ETL": [], "Power BI": [], "Tableau": [], "Excel": [], "Snowflake": [], "Databricks": [], "dbt": [],
    # cloud / devops
    "AWS": ["Amazon Web Services"], "Azure": [], "GCP": ["Google Cloud"], "Docker": [],
    "Kubernetes": ["k8s"], "Terraform": [], "Ansible": [], "Jenkins": [], "GitHub Actions": [],
    "GitLab CI": ["GitLab"], "CI/CD": ["CI CD", "continuous integration"], "Git": [], "Linux": [],
    "Windows Server": [], "Active Directory": [], "Nginx": [], "Grafana": [], "Prometheus": [],
    # ways of working / other
    "REST": ["RESTful", "REST API", "REST APIs"], "GraphQL": [], "gRPC": [], "Microservices": [],
    "Agile": [], "Scrum": [], "Jira": [], "Confluence": [], "ITIL": [], "ServiceNow": [], "SAP": [],
    "Salesforce": [], "Unit testing": ["unit tests"], "Test automation": ["automated testing", "automated tests"],
    "Networking": ["TCP/IP"], "Troubleshooting": [], "Office 365": ["Microsoft 365", "M365", "O365"],
    # ── other professions: terms that are telling, not ordinary words ──
    # finance and accounting
    "IFRS": [], "GAAP": ["US GAAP"], "Accounts payable": [], "Accounts receivable": [],
    "Financial modelling": ["financial modeling"], "Bookkeeping": [], "VAT": [], "Payroll": [],
    "Reconciliation": ["reconciliations"], "QuickBooks": [], "Xero": [], "Bloomberg": [], "AML": [], "KYC": [],
    # sales and marketing
    "CRM": [], "HubSpot": [], "Google Analytics": ["GA4"], "SEO": [], "PPC": ["SEM"], "Google Ads": [],
    "Content marketing": [], "Email marketing": [], "Lead generation": [], "Cold calling": [], "B2B": [],
    "Account management": [], "Copywriting": [], "Market research": [], "Mailchimp": [], "Canva": [],
    # customer support
    "Zendesk": [], "Intercom": [], "Freshdesk": [],
    # people and recruiting
    "Talent acquisition": [], "Workday": [], "SuccessFactors": [], "Employer branding": [],
    "Labour law": ["labor law", "employment law"], "Performance management": [],
    # law
    "Due diligence": [], "GDPR": [], "Litigation": [], "Contract law": [], "Corporate law": [], "Legal research": [],
    # engineering and manufacturing
    "AutoCAD": [], "SolidWorks": [], "CATIA": [], "Siemens NX": [], "PLC": [], "SCADA": [], "Six Sigma": [],
    "Kaizen": [], "ISO 9001": [], "CNC": [], "GD&T": [], "FMEA": [], "MATLAB": [], "Simulink": [], "Revit": [],
    "Technical drawing": ["technical drawings"], "Welding": [], "Hydraulics": [], "Pneumatics": [],
    # logistics
    "Supply chain": [], "Warehouse management": ["WMS"], "Forklift": [], "Incoterms": [],
    "Inventory management": [], "Freight forwarding": [], "Driving licence": ["driving license", "driver's license"],
    # care and health
    "Patient care": [], "First aid": [], "CPR": [], "Medication administration": [],
    "Electronic health records": ["EHR"], "Phlebotomy": [], "Clinical trials": [], "Pharmacovigilance": [],
    # hospitality
    "HACCP": [], "Food safety": [], "Barista": [], "Front desk": [], "Menu planning": [], "Bartending": [],
    # language and teaching
    "Proofreading": [], "Interpreting": [], "TEFL": ["TESOL", "CELTA"], "Lesson planning": [],
    "Classroom management": [], "Subtitling": [], "CAT tools": ["Trados", "memoQ"],
    # design and media
    "Figma": [], "Photoshop": [], "Illustrator": ["Adobe Illustrator"], "InDesign": [], "After Effects": [],
    "Premiere Pro": [], "Typography": [], "Wireframing": ["wireframes"], "Blender": [], "UX": ["user experience"],
    # science and laboratory
    "PCR": [], "HPLC": [], "Cell culture": [], "GLP": [], "GMP": [], "Spectroscopy": [], "Microscopy": [],
    "SPSS": [], "Chromatography": [],
    # construction and trades
    "BIM": [], "Site management": [], "Quantity surveying": [], "Health and safety": ["HSE", "BOZP"],
    "Building regulations": [], "Cost estimation": [],
    # office and public administration
    "Public procurement": [], "Grant writing": [], "Policy analysis": [], "Project management": [],
    "MS Office": ["Microsoft Office"], "PowerPoint": [],
    # spoken languages
    **{name: [] for name in SPOKEN},
}

# Names that are also ordinary words: single letters need language context, the
# rest must be written as _CAPITALISED lists them ("React", not "react to").
_STRICT = {
    "C": r"\bC\s*[/,]\s*C\+\+|\b(?:[Ee]mbedded|ANSI)\s+C\b(?![+#])|\bC\s+(?:programming|language)\b",
    "R": r"\bR\s+(?:programming|language|Shiny)\b|\bRStudio\b"
         r"|\b(?:Python|SQL|SAS)\s*(?:,|/|or|and)\s*R\b(?![&\w])|\bR\s*(?:,|/|or|and)\s*(?:Python|SQL|SAS)\b",
    "Go": r"\bGolang\b|\bGo\s*(?:\(|lang\b|developer|engineer|programming)|\bGo\s*[,/]\s*(?:Python|Java|Rust|Kotlin|C\+\+)"
          r"|(?:Python|Java|Rust|Kotlin|C\+\+)\s*(?:,|/|or|and)\s*Go\b",
    "Spring": r"\bSpring\s*(?:Boot|Framework|MVC|Security|Cloud|Data)\b|\bSpring\b(?=\s*[,/)])",
    "Czech": r"\bCzech\b(?!\s+Republic|\s+market|\s+office|\s+branch|\s+team)",
    "German": r"\bGerman\b(?!y)",
}
# Spellings (a name or one of its other spellings) found only as written here: "ML" not "500 ml", "REST API" or
# "RESTful" still in any case, "the rest of the team" never; "Node.js" and "nodejs" still, "a node" never.
_CAPITALISED = {"React", "Swift", "Express", "Spark", "Rust", "Ruby", "Oracle", "Scala",
                "Excel", "Vue", "Flask", "Angular", "Android", "Git", "Redis", "Kafka", "Airflow",
                "Jira", "Confluence", "Azure", "Docker", "Linux", "English", "French",
                "Xero", "Bloomberg", "Canva", "Intercom", "Workday", "Illustrator", "Blender", "Barista", "Forklift",
                "Node", "ML", "REST"}


def _pattern(name: str, spellings: list[str]) -> re.Pattern:
    if name in _STRICT:
        return re.compile(_STRICT[name])               # case-sensitive on purpose
    parts = []
    for word in [name, *spellings]:
        body = re.escape(word).replace(r"\ ", r"[\s-]+")
        part = rf"(?<![\w+#.]){body}(?![\w+#])"
        parts.append(part if word in _CAPITALISED else f"(?i:{part})")
    return re.compile("|".join(parts))


_PATTERNS = {name: _pattern(name, alts) for name, alts in VOCABULARY.items()}


def extract(text: str) -> list[str]:
    """Vocabulary items mentioned in text, in order of first appearance."""
    return list(_extract(text or ""))


@functools.lru_cache(maxsize=4096)          # the same descriptions are read again on every Insights view
def _extract(text: str) -> tuple[str, ...]:
    hits = []
    for name, pattern in _PATTERNS.items():
        m = pattern.search(text)
        if m:
            hits.append((m.start(), name))
    return tuple(name for _pos, name in sorted(hits))


def read_ahead(texts: list[str], pause: float = 0.004) -> int:
    """Read the given texts now so that asking for them later is immediate; returns how many.

    Meant for a background thread while the window is in use: reading one posting
    is a few hundred searches during which nothing else in the program runs, so
    there is a short rest after each one. Without it the window's own work has to
    queue behind thousands of searches and its animations stutter."""
    import time
    done = 0
    for text in texts:
        if text:
            _extract(text)
            done += 1
            if pause:
                time.sleep(pause)
    return done


# Names a case-blind search finds in ordinary sentences ("I excel at", "a swift reply", "I go"): never a claim to look for
# by name alone. The single letters and the other _STRICT names need their context; these are English words as well.
_ORDINARY = frozenset({*_STRICT, "React", "Swift", "Express", "Spark", "Rust", "Ruby", "Oracle", "Excel", "Flask", "Angular",
                       "Git", "Illustrator", "Blender", "Barista", "Forklift", "Confluence", "Intercom", "Workday",
                       "REST", "RAG", "PLC", "Agile", "Networking", "Interpreting", *SPOKEN})   # "the rest of", "Acme plc"


def claimable_missing(description: str, have: str) -> list[str]:
    """The skills the posting asks for that `have` (the CV and your own notes) does not show, and that a claim check may
    look for by name: what a letter or an answer must not claim as done (#78). Names that are also ordinary words and
    spoken languages are left out (_ORDINARY)."""
    return [k for k in compare(description, have)["missing"] if k not in _ORDINARY]


def spoken_missing(have: str) -> list[str]:
    """The spoken languages (SPOKEN) that `have` (the CV and your own notes) does not show, found as extract() finds them:
    "German" needs its capital, and "Germany" or "Czech Republic" is no language. A letter or an answer that names one of
    these with a level ("German (C1)", "fluent French") claims a skill the person has not shown (#113). Not limited to
    the posting: a letter can claim a language the posting never asks for."""
    return [name for name in SPOKEN if not _PATTERNS[name].search(have or "")]


# A spelling a case-blind search will not find in an ordinary sentence: a digit, a capital after the first letter or a
# sign ("k8s", "TCP/IP", "M365", "SEM"). "Node", "unit tests" or "wireframes" are ordinary words (#78).
_UNLIKE_A_WORD = re.compile(r"\d|.[A-Z]|[^A-Za-z\s]")


def names_of(name: str) -> list[str]:
    """A skill's name and its other spellings ("Kubernetes", "k8s"), so a claim check finds it however the letter writes
    it (#78). A spelling under three letters ("JS") or one that is also an ordinary word (_UNLIKE_A_WORD) is left out."""
    return [name, *(s for s in VOCABULARY.get(name, []) if len(s) >= 3 and _UNLIKE_A_WORD.search(s))]


def compare(description: str, cv_text: str) -> dict[str, list[str]]:
    """Split what the posting asks for into what the CV shows and what it does not."""
    wanted = extract(description)
    have = set(extract(cv_text))
    return {"matched": [k for k in wanted if k in have],
            "missing": [k for k in wanted if k not in have]}
