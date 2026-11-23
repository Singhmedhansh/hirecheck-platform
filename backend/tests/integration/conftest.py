from __future__ import annotations

import io

import pytest
from docx import Document
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.providers.llm.router import LLMRouter
from app.services import container
from tests.helpers import FakeDns, ats_client, html_page, no_search, web

PROFILE = {
    "full_name": "Asha Rao", "email": "asha@example.com", "phone": "+91 98765 43210", "city": "Bengaluru", "country": "India",
    "headline": "Computer science student", "summary": "Final-year student interested in backend engineering.",
    "github_url": "https://github.com/asharao", "linkedin_url": "https://linkedin.com/in/asharao",
    "target_roles": ["Backend Engineer Intern"], "job_types": ["internship"], "preferred_locations": ["Bengaluru"], "work_modes": ["hybrid", "remote"], "experience_level": "student",
    "educations": [{"institution": "RV College of Engineering", "degree": "B.E.", "field_of_study": "Computer Science", "start_year": 2022, "end_year": 2026, "status": "studying", "grade": "8.9 CGPA"}],
    "skills": [{"name": "Python", "category": "language"}, {"name": "SQL", "category": "language"}, {"name": "FastAPI", "category": "framework"}, {"name": "Git", "category": "tool"}],
    "projects": [{"name": "Campus Cab Pool", "description": "A ride sharing web app for campus.", "technologies": ["Python", "FastAPI", "PostgreSQL"],
                  "bullets": ["Built REST APIs with FastAPI and PostgreSQL for 3 user roles", "Wrote unit tests with pytest"]}],
    "experiences": [{"organisation": "Open Source Club", "role": "Backend Intern", "kind": "internship", "start_date": "2025-05-01", "end_date": "2025-07-31",
                     "bullets": ["Fixed 12 bugs in a Python service", "Added CI checks with GitHub Actions"]}],
    "achievements": [{"kind": "certification", "title": "Python for Everybody", "issuer": "Coursera", "year": 2024}],
}


def put_profile(c, **over):
    body = {**PROFILE, **over}
    r = c.put("/api/v1/profile", json=body)
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture()
def world(db_engine):
    """Fixture web, DNS, ATS boards and an LLM router with no providers: fully offline and deterministic."""
    acme_home = html_page("Acme Robotics", "Acme Robotics builds warehouse robots.")
    acme_jobs = html_page("Careers at Acme Robotics", "<ul><li>Backend Engineer Intern - Bengaluru</li></ul>")
    container.overrides.update({
        "fetcher": web({
            "acme-robotics.example/": (200, "text/html", acme_home),
            "acme-robotics.example/careers": (200, "text/html", acme_jobs),
            "jobs.example.org/posting/1": (200, "text/html", html_page("Data Analyst", "Globex Corp is hiring a Data Analyst in Pune. Requirements: SQL, Python, Excel. Interview and test. Location: Pune")),
        }),
        "dns": FakeDns(),
        "ats_client": ats_client(),
        "search": no_search(),
        "router": LLMRouter({}, []),
    })
    yield container.overrides
    container.overrides.clear()


def docx_bytes(lines: list[str]) -> bytes:
    d = Document()
    for l in lines:
        d.add_paragraph(l)
    b = io.BytesIO()
    d.save(b)
    return b.getvalue()


def pdf_bytes(lines: list[str]) -> bytes:
    b = io.BytesIO()
    c = canvas.Canvas(b, pagesize=A4)
    y = 800
    for l in lines:
        c.drawString(50, y, l)
        y -= 16
    c.save()
    return b.getvalue()


RESUME_LINES = [
    "ASHA RAO", "asha@example.com | +91 98765 43210 | Bengaluru", "github.com/asharao | linkedin.com/in/asharao", "",
    "EDUCATION", "B.E. in Computer Science, RV College of Engineering", "2022 - 2026  CGPA: 8.9", "",
    "EXPERIENCE", "Backend Intern, Open Source Club   May 2025 - Jul 2025", "- Fixed 12 bugs in a Python service", "- Added CI checks with GitHub Actions", "",
    "PROJECTS", "Campus Cab Pool", "- Built REST APIs with FastAPI and PostgreSQL", "Tech: Python, FastAPI, PostgreSQL", "",
    "SKILLS", "Languages: Python, SQL", "Tools: Git, Docker", "",
    "CERTIFICATIONS", "Python for Everybody - Coursera 2024",
]

SCAM_TEXT = "Urgent hiring! Work from home data entry, earn Rs 45000 per week. Selection guaranteed, no interview. Pay Rs 1500 registration fee to UPI ID hrdesk123@ybl today only and share the OTP we send to activate your account."
GOOD_TEXT = "Acme Robotics is hiring a Backend Engineer Intern\nLocation: Bengaluru\nStipend: Rs 25,000 per month\n\nRequirements:\n- Python and SQL\n- FastAPI\nNice to have: Docker\n\nSelection process: coding test and interview.\nApply at https://acme-robotics.example/careers or email talent@acme-robotics.example"
