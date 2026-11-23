"""Controlled skills dictionary: canonical name -> aliases. Used for extraction, matching and the no-invention guard."""
from __future__ import annotations

import re

# canonical: (category, [aliases])
_RAW: dict[str, tuple[str, list[str]]] = {
    # languages
    "Python": ("language", ["python3", "py"]),
    "Java": ("language", ["core java", "java se"]),
    "JavaScript": ("language", ["js", "ecmascript", "es6"]),
    "TypeScript": ("language", ["ts"]),
    "C++": ("language", ["cpp", "c plus plus"]),
    "C": ("language", ["c language"]),
    "C#": ("language", ["c sharp", "csharp"]),
    "Go": ("language", ["golang"]),
    "Rust": ("language", []),
    "Kotlin": ("language", []),
    "Swift": ("language", []),
    "PHP": ("language", []),
    "Ruby": ("language", []),
    "R": ("language", ["r language", "r programming"]),
    "Scala": ("language", []),
    "SQL": ("language", ["structured query language"]),
    "Bash": ("language", ["shell scripting", "shell"]),
    "MATLAB": ("language", []),
    "HTML": ("language", ["html5"]),
    "CSS": ("language", ["css3"]),
    # frameworks / libs
    "React": ("framework", ["reactjs", "react.js"]),
    "Next.js": ("framework", ["nextjs", "next js"]),
    "Node.js": ("framework", ["nodejs", "node js", "node"]),
    "Express": ("framework", ["express.js", "expressjs"]),
    "Angular": ("framework", ["angularjs"]),
    "Vue": ("framework", ["vue.js", "vuejs"]),
    "Django": ("framework", []),
    "Flask": ("framework", []),
    "FastAPI": ("framework", ["fast api"]),
    "Spring Boot": ("framework", ["springboot", "spring"]),
    ".NET": ("framework", ["dotnet", "asp.net", ".net core"]),
    "Tailwind CSS": ("framework", ["tailwind", "tailwindcss"]),
    "Bootstrap": ("framework", []),
    "Flutter": ("framework", []),
    "React Native": ("framework", ["reactnative"]),
    "Android": ("framework", ["android development", "android sdk"]),
    "TensorFlow": ("framework", ["tensor flow"]),
    "PyTorch": ("framework", ["torch"]),
    "Keras": ("framework", []),
    "scikit-learn": ("framework", ["sklearn", "scikit learn"]),
    "Pandas": ("framework", []),
    "NumPy": ("framework", ["numpy"]),
    "OpenCV": ("framework", ["opencv"]),
    "Hugging Face": ("framework", ["huggingface", "transformers"]),
    "LangChain": ("framework", ["lang chain"]),
    # data / ml
    "Machine Learning": ("domain", ["ml", "machine-learning"]),
    "Deep Learning": ("domain", ["dl", "neural networks"]),
    "Natural Language Processing": ("domain", ["nlp"]),
    "Computer Vision": ("domain", ["cv"]),
    "Generative AI": ("domain", ["genai", "gen ai", "llm", "llms", "large language models"]),
    "Data Analysis": ("domain", ["data analytics", "data analyst", "analytics"]),
    "Data Science": ("domain", []),
    "Data Structures": ("domain", ["dsa", "data structures and algorithms", "algorithms"]),
    "Statistics": ("domain", ["statistical analysis"]),
    "Data Visualization": ("domain", ["data visualisation", "dashboarding"]),
    "ETL": ("domain", ["data pipelines", "data pipeline"]),
    "Power BI": ("tool", ["powerbi"]),
    "Tableau": ("tool", []),
    "Excel": ("tool", ["microsoft excel", "ms excel", "advanced excel"]),
    # data stores
    "PostgreSQL": ("tool", ["postgres", "postgresql"]),
    "MySQL": ("tool", []),
    "MongoDB": ("tool", ["mongo"]),
    "SQLite": ("tool", []),
    "Redis": ("tool", []),
    "Firebase": ("tool", []),
    "Supabase": ("tool", []),
    "Elasticsearch": ("tool", []),
    "Spark": ("tool", ["apache spark", "pyspark"]),
    "Hadoop": ("tool", []),
    "Kafka": ("tool", ["apache kafka"]),
    # devops / cloud
    "Docker": ("tool", ["containers", "containerization"]),
    "Kubernetes": ("tool", ["k8s"]),
    "AWS": ("tool", ["amazon web services", "ec2", "s3"]),
    "Azure": ("tool", ["microsoft azure"]),
    "Google Cloud": ("tool", ["gcp", "google cloud platform"]),
    "Linux": ("tool", ["unix"]),
    "Git": ("tool", ["version control"]),
    "GitHub": ("tool", []),
    "CI/CD": ("tool", ["ci cd", "continuous integration", "github actions", "jenkins"]),
    "Terraform": ("tool", []),
    "REST APIs": ("domain", ["rest api", "restful", "rest", "api development", "apis"]),
    "GraphQL": ("domain", []),
    "Microservices": ("domain", ["microservice"]),
    "System Design": ("domain", ["low level design", "high level design"]),
    "Object-Oriented Programming": ("domain", ["oop", "oops", "object oriented"]),
    "Testing": ("domain", ["unit testing", "pytest", "jest", "test automation", "qa testing"]),
    "Selenium": ("tool", []),
    "Cybersecurity": ("domain", ["cyber security", "information security", "infosec"]),
    "Networking": ("domain", ["computer networks", "tcp/ip"]),
    "Embedded Systems": ("domain", ["embedded c", "embedded"]),
    "IoT": ("domain", ["internet of things"]),
    "Arduino": ("tool", []),
    "Raspberry Pi": ("tool", []),
    "VLSI": ("domain", []),
    "AutoCAD": ("tool", []),
    "SolidWorks": ("tool", []),
    # design / product
    "Figma": ("tool", []),
    "UI/UX Design": ("domain", ["ux design", "ui design", "user experience", "ui ux", "ux research"]),
    "Adobe Photoshop": ("tool", ["photoshop"]),
    "Product Management": ("domain", ["product manager"]),
    "Agile": ("domain", ["scrum", "kanban"]),
    "JIRA": ("tool", ["jira"]),
    # business / soft
    "Communication": ("soft", ["communication skills", "verbal communication", "written communication"]),
    "Teamwork": ("soft", ["team player", "collaboration"]),
    "Leadership": ("soft", []),
    "Problem Solving": ("soft", ["problem-solving", "analytical skills", "analytical thinking"]),
    "Project Management": ("domain", []),
    "Digital Marketing": ("domain", ["seo", "social media marketing", "sem"]),
    "Content Writing": ("domain", ["copywriting", "technical writing"]),
    "Sales": ("domain", ["business development"]),
    "Customer Support": ("domain", ["customer service", "customer care"]),
    "Accounting": ("domain", ["tally", "bookkeeping"]),
    "Financial Analysis": ("domain", ["financial modelling", "financial modeling"]),
}

SKILLS: dict[str, str] = {k: v[0] for k, v in _RAW.items()}
_ALIAS_TO_CANON: dict[str, str] = {}
for canon, (_, aliases) in _RAW.items():
    _ALIAS_TO_CANON[canon.lower()] = canon
    for a in aliases:
        _ALIAS_TO_CANON[a.lower()] = canon

# Very short or ambiguous aliases must be matched case-sensitively as standalone tokens.
_AMBIGUOUS = {"c", "r", "go", "py", "js", "ts", "ml", "dl", "cv", "rest", "node", "spring", "shell", "embedded", "analytics", "containers", "s3", "ec2", "sem", "seo", "sales"}


def canonical_skill(name: str) -> str | None:
    n = re.sub(r"\s+", " ", (name or "").strip().lower())
    return _ALIAS_TO_CANON.get(n)


def normalise_skill(name: str) -> str:
    """Canonical name if we know it, otherwise the cleaned original."""
    return canonical_skill(name) or re.sub(r"\s+", " ", (name or "").strip())


def _term_regex(term: str) -> re.Pattern[str]:
    esc = re.escape(term)
    # word-ish boundaries that also work for terms like C++, C#, .NET, Node.js
    return re.compile(rf"(?<![A-Za-z0-9+#.]){esc}(?![A-Za-z0-9+#]|\.[A-Za-z0-9])", re.I)


_COMPILED: list[tuple[str, str, re.Pattern[str], bool]] = []
for _alias, _canon in sorted(_ALIAS_TO_CANON.items(), key=lambda kv: -len(kv[0])):
    _COMPILED.append((_alias, _canon, _term_regex(_alias), _alias in _AMBIGUOUS))


def extract_skills(text: str) -> list[str]:
    """Find known skills mentioned in free text. Ambiguous short aliases only count in an obvious skill context."""
    found: dict[str, int] = {}
    t = text or ""
    for alias, canon, rx, ambiguous in _COMPILED:
        m = rx.search(t)
        if not m:
            continue
        if ambiguous:
            # Require the exact casing used by the skill ("Go", "R", "C") and a skills-ish neighbourhood.
            span = t[max(0, m.start() - 40) : m.end() + 40].lower()
            exact_case = t[m.start() : m.end()] in {canon, canon.upper(), canon.lower()} and len(alias) > 2
            if not (exact_case or re.search(r"skill|proficien|experience|knowledge|language|programming|stack|tools?|familiar|hands-on", span)):
                continue
            if alias in {"c", "r", "go"} and t[m.start() : m.end()] not in {canon}:
                continue
        found.setdefault(canon, m.start())
    return [c for c, _ in sorted(found.items(), key=lambda kv: kv[1])]


def skill_category(name: str) -> str:
    return SKILLS.get(normalise_skill(name), "")
