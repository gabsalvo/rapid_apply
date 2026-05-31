# -*- coding: utf-8 -*-
"""
YOUR content lives here — this is the only file most people need to edit.

Everything below is EXAMPLE data for a fictional "Alex Rivera". Replace it with
your own. It's plain data (no code logic): the scripts handle all LaTeX escaping,
turn ` - ` into an en-dash, ` | ` into a thin bar separator, etc.

Two CV "variants" share all of this content and differ only in (a) the Profile
summary and (b) the order in which experience entries appear. Add, rename, or
remove variants freely via ROLE_TITLES / PROFILES / EXPERIENCE_ORDER.
"""

PERSONAL = {
    "name": "Alex Rivera",
    "email": "alex@example.com",
    "phone": "+1 555 010 1234",
    "website": "alexrivera.dev",
    "website_url": "https://alexrivera.dev",
    "linkedin_label": "LinkedIn",
    "linkedin_url": "https://www.linkedin.com/in/alexrivera/",
    "github_label": "GitHub",
    "github_url": "https://github.com/alexrivera",
    # The line under your contacts. " | " becomes a thin bar separator.
    "location_line": "Amsterdam, NL | EU work authorization | Available immediately",
}

# The variant key -> the human role title used in docs (and woven into the prose
# via {role}). The CLI --role and the GUI dropdown are built from these keys.
ROLE_TITLES = {
    "data": "Data Engineer",
    "backend": "Backend Engineer",
}

# {role} is filled with the role title so the role reads naturally in the first
# sentence (you can use {role} in a custom summary too).
PROFILES = {
    "data": (
        "{role} who builds reliable data pipelines that turn raw, messy data into "
        "decisions teams can act on. Comfortable across ingestion, transformation, "
        "and the cloud and DevOps tooling needed to run it in production."
    ),
    "backend": (
        "{role} who designs and ships dependable backend services and APIs. "
        "Comfortable owning a feature from database schema to deployment, with the "
        "CI/CD and observability to keep it healthy."
    ),
}

# Experience entries, keyed by id. Each:
#   role, tag, company, location, dates, bullets
#   bullet_presets (optional): named alternate bullet sets, selectable in the GUI.
EXPERIENCE = {
    "acme": {
        "role": "Data Engineer",
        "tag": "Full-time",
        "company": "ACME Analytics",
        "location": "Remote",
        "dates": "2023 - Present",
        "bullets": [
            "Designed and operate batch and streaming data pipelines (Python, SQL, "
            "Airflow) feeding analytics used across the company.",
            "Built dashboards and data-quality checks that turned ad-hoc reporting "
            "into a monitored, self-serve platform.",
            "Cut pipeline runtime ~40% by reworking transformations and adding "
            "incremental loads.",
        ],
        "bullet_presets": {
            "infra-focused": [
                "Own the data platform end to end: ingestion, transformation, "
                "orchestration (Airflow), and the AWS infrastructure behind it.",
                "Automated data-quality checks and alerting, turning ad-hoc "
                "reporting into a monitored, self-serve system.",
            ],
            "impact-focused": [
                "Cut pipeline runtime ~40% and reduced data incidents by adding "
                "incremental loads, tests, and alerting.",
                "Partnered with analysts to ship the metrics that drive weekly "
                "decisions.",
            ],
        },
    },
    "freelance": {
        "role": "Software Consultant",
        "tag": "Freelance",
        "company": "Self-employed",
        "location": "Remote",
        "dates": "2021 - 2023",
        "bullets": [
            "Built and shipped backend services and REST APIs for small businesses "
            "(Python, PostgreSQL, Docker).",
            "Set up CI/CD pipelines (GitHub Actions) and cloud deployments (AWS) for "
            "reliable, repeatable releases.",
        ],
        "bullet_presets": {
            "backend-focused": [
                "Designed and shipped backend services and REST APIs end to end "
                "(Python, PostgreSQL, Docker), from schema to deployment.",
                "Set up CI/CD (GitHub Actions) and AWS deployments for repeatable, "
                "low-drama releases.",
            ],
        },
    },
    "startup": {
        "role": "Software Engineer",
        "tag": "Internship",
        "company": "StartupCo",
        "location": "Amsterdam, NL",
        "dates": "2020 - 2021",
        "bullets": [
            "Shipped features across a Python/TypeScript stack and added the test "
            "coverage that let the team deploy daily.",
        ],
    },
}

# Order of experience entries per variant (the main per-variant difference).
EXPERIENCE_ORDER = {
    "data": ["acme", "freelance", "startup"],
    "backend": ["freelance", "acme", "startup"],
}

# Education. Use **bold** inside details for inline bold labels.
EDUCATION = [
    {
        "degree": "MSc Computer Science",
        "school": "Example University",
        "location": "Amsterdam, NL",
        "dates": "2019 - 2021",
        "details": (
            "**Coursework:** distributed systems, databases, machine learning, "
            "software engineering. **Thesis:** scalable stream processing."
        ),
    },
    {
        "degree": "BSc Software Engineering",
        "school": "State University",
        "location": "City, Country",
        "dates": "Graduated 2019",
        "details": (
            "**Coursework:** algorithms & data structures, operating systems, "
            "networks, databases."
        ),
    },
]

# Technical skills, grouped: (bold label, items).
SKILLS = [
    ("Data & AI",
     "Python (pandas, NumPy, scikit-learn), SQL, Airflow, time-series analysis."),
    ("Backend & DevOps",
     "Docker, Kubernetes, CI/CD (GitHub Actions), AWS, PostgreSQL, Linux."),
    ("Languages (programming)",
     "Python, Go, TypeScript, Java."),
    ("Languages (spoken)",
     "English (Native), Spanish (Fluent)."),
]

# Cover-letter prose, assembled into the body in this order:
#   hook -> why_me -> mapping[variant] -> extra[variant] (if "longer body")
#   -> your custom paragraph (if any) -> close.
# These strings are LaTeX-ready (write --- for an em dash, \& for an ampersand).
# {company}, {role}, {detail}, {name} are filled per application.
COVER_LETTER = {
    "hook": (
        "I am applying for the {role} role at {company} --- and {detail} is exactly "
        "the kind of problem I want to work on."
    ),
    "why_me": (
        "I am a software engineer who builds systems that hold up in production. "
        "Across several roles the thread is the same: I take an ambiguous problem, "
        "build the pipelines, services, and tooling around it, and ship something "
        "people can rely on rather than only a prototype."
    ),
    "mapping": {
        "data": (
            "That translates directly into the work. I design data pipelines "
            "(Python, SQL, Airflow), run analysis, and surface results through "
            "dashboards non-specialists can use --- owning a problem from raw data "
            "through to the decision it supports."
        ),
        "backend": (
            "That translates directly into the work. I design and ship backend "
            "services and APIs (Python, PostgreSQL, Docker) with the CI/CD and "
            "observability to keep them healthy --- owning a feature from schema to "
            "deployment."
        ),
    },
    "extra": {
        "data": (
            "What I enjoy most is the messy middle: taking data that does not arrive "
            "clean, finding the failure modes hiding in it, and turning that into "
            "something a team can monitor and act on."
        ),
        "backend": (
            "What I enjoy most is turning fuzzy requirements into a dependable "
            "service: clear interfaces, sensible tests, and deployments that do not "
            "keep people up at night."
        ),
    },
    "close": (
        "I would welcome the chance to talk about how I could contribute at "
        "{company}. My CV is attached."
    ),
}

# Cold-email pieces (plain text). {company}, {role}, {detail}, {name} allowed.
COLD_EMAIL = {
    "subject_tag": "software engineer who ships real systems",
    "who_i_am": "a software engineer who has shipped real systems in production, "
                "not just prototypes",
    "value": "help you turn messy requirements into reliable services and tooling "
             "your team can act on",
    "ask": "Would you be open to a short 15-minute call in the next week or two to "
           "see if there's a fit?",
}

CONFIG = {
    "personal": PERSONAL,
    "role_titles": ROLE_TITLES,
    "profiles": PROFILES,
    "experience": EXPERIENCE,
    "experience_order": EXPERIENCE_ORDER,
    "education": EDUCATION,
    "skills": SKILLS,
    "cover_letter": COVER_LETTER,
    "cold_email": COLD_EMAIL,
}
