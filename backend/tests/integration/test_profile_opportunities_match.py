import io

import fitz
import pytest
from docx import Document

from app.providers.llm.base import ProviderError
from app.providers.llm.router import LLMRouter
from app.services import container
from tests.helpers import ScriptedProvider, nosleep, search_router, ats_client
from app.providers.search.base import SearchResult
from tests.integration.conftest import GOOD_TEXT, PROFILE, RESUME_LINES, SCAM_TEXT, docx_bytes, pdf_bytes, put_profile, world  # noqa: F401


# ------------------------------- profile + resume import -------------------------------
def test_profile_roundtrip_keeps_ids_stable_and_scores_completeness(user_client):
    p = put_profile(user_client)
    assert p["completeness"] >= 90 and p["skills"][0]["id"]
    ids = {s["name"]: s["id"] for s in p["skills"]}
    p["skills"] = [s for s in p["skills"] if s["name"] != "Git"] + [{"name": "Docker", "category": "tool"}]
    again = user_client.put("/api/v1/profile", json=p).json()
    assert {s["name"]: s["id"] for s in again["skills"] if s["name"] in ids}["Python"] == ids["Python"]  # upsert, not recreate
    assert "Git" not in {s["name"] for s in again["skills"]}


def test_skill_names_are_normalised_through_the_dictionary(user_client):
    p = put_profile(user_client, skills=[{"name": "sklearn"}, {"name": "reactjs"}])
    assert {s["name"] for s in p["skills"]} == {"scikit-learn", "React"}


@pytest.mark.parametrize("maker", [docx_bytes, pdf_bytes])
def test_resume_import_creates_a_reviewable_draft_not_a_profile_change(user_client, world, maker):
    ext = "docx" if maker is docx_bytes else "pdf"
    r = user_client.post("/api/v1/profile/import-resume", files={"file": (f"resume.{ext}", maker(RESUME_LINES), "application/octet-stream")})
    assert r.status_code == 200, r.text
    d = r.json()
    x = d["extracted"]
    assert x["email"] == "asha@example.com" and "Python" in {s["name"] for s in x["skills"]}
    assert all(s["confirmed"] is False and s["provenance"] == "resume_extracted" for s in x["skills"])
    assert x["educations"] and x["educations"][0]["confirmed"] is False
    assert any("Campus Cab Pool" in p["name"] for p in x["projects"])
    # profile untouched until the user applies the reviewed draft
    assert user_client.get("/api/v1/profile").json()["skills"] == []
    merged = user_client.get(f"/api/v1/profile/import-drafts/{d['id']}?merged=true").json()["extracted"]
    for s in merged["skills"]:
        s["confirmed"] = s["name"] != "Docker"  # the user confirms all but one
    applied = user_client.post(f"/api/v1/profile/import-drafts/{d['id']}/apply", json=merged).json()
    assert {s["name"]: s["confirmed"] for s in applied["skills"]}["Python"] is True
    assert user_client.post(f"/api/v1/profile/import-drafts/{d['id']}/apply", json=merged).status_code == 409


def test_resume_import_uses_ai_only_with_consent_and_never_inserts_unseen_values(user_client, world):
    cloud = ScriptedProvider("gemini", ['{"full_name": "Fabricated Name", "skills": [{"name": "Quantum Welding"}]}'], cloud=True)
    world["router"] = LLMRouter({"gemini": cloud}, ["gemini"], sleep=nosleep)
    files = {"file": ("resume.docx", docx_bytes(RESUME_LINES), "application/octet-stream")}
    r = user_client.post("/api/v1/profile/import-resume", files=files).json()
    assert cloud.calls == 0 and r["method"] == "deterministic"  # no consent, so no cloud call
    # consent granted but platform switch still off -> still local only
    user_client.put("/api/v1/consents", json={"category": "resume", "granted": True})
    user_client.post("/api/v1/profile/import-resume", files=files)
    assert cloud.calls == 0


def test_resume_import_with_platform_and_user_consent_filters_invented_values(user_client, world, monkeypatch):
    from app.core import config

    monkeypatch.setenv("ALLOW_CLOUD_AI_FOR_PERSONAL_DATA", "true")
    config.reset_settings_cache()
    try:
        cloud = ScriptedProvider("gemini", ['{"skills": [{"name": "Quantum Welding"}, {"name": "Python"}], "full_name": "Fabricated Name"}'], cloud=True)
        world["router"] = LLMRouter({"gemini": cloud}, ["gemini"], sleep=nosleep)
        user_client.put("/api/v1/consents", json={"category": "resume", "granted": True})
        r = user_client.post("/api/v1/profile/import-resume", files={"file": ("resume.docx", docx_bytes(RESUME_LINES), "application/octet-stream")}).json()
        assert cloud.calls == 1
        names = {s["name"] for s in r["extracted"]["skills"]}
        assert "Quantum Welding" not in names and r["extracted"]["full_name"] != "Fabricated Name"
    finally:
        monkeypatch.delenv("ALLOW_CLOUD_AI_FOR_PERSONAL_DATA")
        config.reset_settings_cache()


def test_resume_upload_validation(user_client):
    f = lambda name, data: user_client.post("/api/v1/profile/import-resume", files={"file": (name, data, "application/octet-stream")})
    assert f("r.exe", b"MZ" + b"0" * 100).status_code == 422
    assert f("r.pdf", b"not really a pdf").status_code == 422  # magic bytes checked, not just the extension
    assert f("r.docx", b"PK\x03\x04junk").status_code == 422
    assert f("r.pdf", b"").status_code == 422
    assert f("r.png", b"\x89PNG\r\n\x1a\n" + b"0" * 50).status_code == 422  # images are not accepted for resumes
    big = b"%PDF-" + b"0" * (13 * 1024 * 1024)
    assert f("r.pdf", big).status_code == 422


def test_scanned_pdf_without_text_gets_a_clear_message(user_client):
    doc = fitz.open()
    doc.new_page()
    r = user_client.post("/api/v1/profile/import-resume", files={"file": ("scan.pdf", doc.tobytes(), "application/pdf")})
    assert r.status_code == 422 and "no selectable text" in r.json()["detail"]


# ------------------------------- opportunities + verification -------------------------------
def test_scam_text_is_flagged_with_traceable_evidence(user_client, world):
    o = user_client.post("/api/v1/opportunities", json={"text": SCAM_TEXT}).json()
    assert o["reviewed"] is False  # the user must see/correct extracted fields first
    v = user_client.post(f"/api/v1/opportunities/{o['id']}/verify").json()
    assert v["risk_level"] == "severe" and v["verdict"] == "Significant concerns" and v["automation_blocked"]
    codes = {f["rule_code"]: f for f in v["flags"]}
    assert {"PAYMENT_TO_PERSONAL_ACCOUNT", "GUARANTEED_SELECTION", "SENSITIVE_CREDENTIAL_REQUEST"} <= set(codes)
    assert all(f["matched_text"] and f["explanation"] and f["heuristic"] for f in v["flags"])
    assert "not a probability" in v["disclaimer"]
    assert any(e["source_type"] == "user_text" and e["tier"] == 5 for e in v["evidence"])
    assert v["coverage_total"] >= 1 and 0 <= v["coverage_done"] <= v["coverage_total"]


def test_genuine_listing_on_official_site_scores_with_coverage(user_client, world):
    o = user_client.post("/api/v1/opportunities", json={"text": GOOD_TEXT}).json()
    assert o["company"] == "Acme Robotics" and o["recruiter_email"] == "talent@acme-robotics.example"
    v = user_client.post(f"/api/v1/opportunities/{o['id']}/verify").json()
    by = {c["code"]: c["status"] for c in v["checks"]}
    assert by["OFFICIAL_MATCH"] == "PASS" and by["EMPLOYER_IDENTITY"] == "PASS" and by["CONTACT_CONSISTENCY"] == "PASS" and by["PROCESS_RISK"] == "PASS"
    assert v["score"] and v["score"] >= 60 and v["coverage_done"] >= 5
    assert v["providers_used"]["search"] == "not_configured"  # honest about what was not available
    assert user_client.get(f"/api/v1/opportunities/{o['id']}/verification").json()["id"] == v["id"]
    assert user_client.get(f"/api/v1/opportunities/{o['id']}/evidence").json()
    assert len(user_client.get(f"/api/v1/opportunities/{o['id']}/history").json()) == 1


def test_user_can_correct_extracted_fields_before_verifying(user_client, world):
    o = user_client.post("/api/v1/opportunities", json={"text": "Interesting role. Requirements: Python. Contact hr@acme-robotics.example about the Backend Engineer Intern vacancy " * 2}).json()
    fixed = user_client.patch(f"/api/v1/opportunities/{o['id']}", json={"company": "Acme Robotics", "role": "Backend Engineer Intern", "location": "Bengaluru"}).json()
    assert fixed["company"] == "Acme Robotics" and fixed["reviewed"] is True


def test_manual_entry_always_works_with_no_keys(user_client, world):
    r = user_client.post("/api/v1/opportunities/manual", json={"company": "Acme Robotics", "role": "Backend Engineer Intern", "company_domain": "acme-robotics.example", "application_url": "https://acme-robotics.example/careers"})
    assert r.status_code == 201 and r.json()["reviewed"] is True
    v = user_client.post(f"/api/v1/opportunities/{r.json()['id']}/verify").json()
    assert {c["code"]: c["status"] for c in v["checks"]}["OFFICIAL_MATCH"] == "PASS"
    assert user_client.post("/api/v1/opportunities/manual", json={}).status_code == 422


def test_thin_unknown_company_is_insufficient_not_fraudulent(user_client, world):
    o = user_client.post("/api/v1/opportunities/manual", json={"company": "Nova Labs", "role": "Analyst"}).json()
    v = user_client.post(f"/api/v1/opportunities/{o['id']}/verify").json()
    assert v["verdict"] == "Insufficient evidence" and v["score"] is None and v["risk_level"] == "none"
    assert not any(c["status"] == "FAIL" for c in v["checks"] if c["code"] not in ("COMPLETENESS",))


def test_url_ingest_reads_a_public_page(user_client, world):
    r = user_client.post("/api/v1/opportunities/ingest-url", json={"url": "https://jobs.example.org/posting/1"})
    assert r.status_code == 201, r.text
    o = r.json()
    assert o["source_type"] == "url" and "Data Analyst" in o["role"] and {"SQL", "Python"} <= set(o["required_skills"])
    assert user_client.post("/api/v1/opportunities/ingest-url", json={"url": "https://jobs.example.org/posting/1"}).json()["id"] == o["id"]  # deduplicated


@pytest.mark.parametrize("url", ["http://127.0.0.1:8000/admin", "http://localhost/x", "file:///etc/passwd", "https://www.linkedin.com/jobs/view/1", "http://169.254.169.254/latest/meta-data"])
def test_url_ingest_refuses_unsafe_and_portal_links_with_a_fallback_hint(user_client, world, url):
    r = user_client.post("/api/v1/opportunities/ingest-url", json={"url": url})
    assert r.status_code == 422
    d = r.json()["detail"]
    assert isinstance(d, dict) and d["message"] and d["fallback"]


def test_ats_job_url_is_read_through_the_public_api(user_client, world):
    r = user_client.post("/api/v1/opportunities/ingest-url", json={"url": "https://boards.greenhouse.io/acme/jobs/111"})
    assert r.status_code == 201, r.text
    o = r.json()
    assert o["ats"] == "greenhouse" and o["ats_board"] == "acme" and o["role"] == "Backend Engineer Intern" and o["company"] == "Acme Robotics"
    v = user_client.post(f"/api/v1/opportunities/{o['id']}/verify").json()
    assert {c["code"]: c["status"] for c in v["checks"]}["OFFICIAL_MATCH"] == "PASS"


def test_document_upload_extracts_and_pdf_without_text_is_explained(user_client, world):
    r = user_client.post("/api/v1/opportunities/upload", files={"file": ("ad.docx", docx_bytes(GOOD_TEXT.split("\n")), "application/octet-stream")})
    assert r.status_code == 201 and r.json()["company"] == "Acme Robotics"
    blank = fitz.open()
    blank.new_page()
    bad = user_client.post("/api/v1/opportunities/upload", files={"file": ("s.pdf", blank.tobytes(), "application/pdf")})
    assert bad.status_code == 422 and bad.json()["detail"]["fallback"]


def test_image_upload_reports_ocr_unavailable_clearly(user_client, world, monkeypatch):
    from app.services.intake import documents

    monkeypatch.setattr(documents, "ocr_available", lambda: (False, "OCR is not set up on this computer. Install Tesseract or paste the text instead."))
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 64
    r = user_client.post("/api/v1/opportunities/upload", files={"file": ("shot.png", png, "image/png")})
    assert r.status_code == 422 and "Tesseract" in r.json()["detail"]["message"]


def test_search_results_are_leads_and_reputation_uses_them(user_client, world):
    world["search"] = search_router([SearchResult("Acme Robotics review", "https://news.example.net/acme", "Acme Robotics opens a Bengaluru office. Employees praise the culture.", "fake"),
                                     SearchResult("Acme Robotics company profile", "https://biz.example.org/acme", "Acme Robotics is a robotics firm in Bengaluru.", "fake")])
    o = user_client.post("/api/v1/opportunities/manual", json={"company": "Acme Robotics", "role": "Backend Engineer Intern", "company_domain": "acme-robotics.example"}).json()
    v = user_client.post(f"/api/v1/opportunities/{o['id']}/verify").json()
    assert {c["code"]: c["status"] for c in v["checks"]}["REPUTATION"] == "PASS"
    assert v["providers_used"]["search"] == "fake"


def test_opportunity_create_ai_assist_failure_degrades_gracefully(user_client, world):
    world["router"] = LLMRouter({"g": ScriptedProvider("g", [ProviderError("server")] * 3)}, ["g"], sleep=nosleep)
    r = user_client.post("/api/v1/opportunities", json={"text": "A vague note about a vacancy in Pune and nothing else worth parsing here at all really."})
    assert r.status_code == 201  # the failure never reaches the user as an error


# ------------------------------- discovery + match -------------------------------
def test_discovery_reads_boards_dedupes_and_ranks_by_match(user_client, world):
    put_profile(user_client)
    user_client.post("/api/v1/discovery/sources", json={"kind": "greenhouse", "token": "acme", "label": "Acme Robotics"})
    user_client.post("/api/v1/discovery/sources", json={"kind": "lever", "token": "globex", "label": "Globex"})
    body = {"keywords": ["Intern"], "skills": ["Python"], "use_search": True}
    r = user_client.post("/api/v1/jobs/discover", json=body).json()
    titles = [o["role"] for o in r["opportunities"]]
    assert "Backend Engineer Intern" in titles and "Frontend Developer Intern" in titles and "Senior Data Scientist" not in titles
    assert r["new_count"] == 2
    assert any(s["status"] == "not_configured" for s in r["sources"])  # honest: no search provider
    assert r["opportunities"][0]["match_score"] >= r["opportunities"][-1]["match_score"]
    again = user_client.post("/api/v1/jobs/discover", json=body).json()
    assert again["new_count"] == 0 and len(again["opportunities"]) == 2  # deduplicated
    assert len(user_client.get("/api/v1/opportunities").json()) == 2


def test_discovery_with_nothing_configured_is_honest_and_empty(user_client, world):
    r = user_client.post("/api/v1/jobs/discover", json={"keywords": ["x"]}).json()
    assert r["opportunities"] == [] and r["notes"] and r["sources"][0]["status"] == "not_configured"


def test_discovery_reports_a_failing_board_without_failing_the_request(user_client, world):
    user_client.post("/api/v1/discovery/sources", json={"kind": "greenhouse", "token": "doesnotexist", "label": "Nope"})
    r = user_client.post("/api/v1/jobs/discover", json={"use_search": False}).json()
    assert r["sources"][0]["status"] == "error"


def test_search_leads_are_stored_as_unverified_and_never_fetched_from_linkedin(user_client, world):
    world["search"] = search_router([SearchResult("Backend Intern - Acme", "https://www.linkedin.com/jobs/view/123", "Backend Intern at Acme", "fake")])
    r = user_client.post("/api/v1/jobs/discover", json={"keywords": ["Backend"], "use_boards": False}).json()
    o = r["opportunities"][0]
    assert o["source_type"] == "search" and any("lead" in w.lower() for w in o["warnings"])


def test_source_validation_and_duplicates(user_client):
    assert user_client.post("/api/v1/discovery/sources", json={"kind": "greenhouse", "token": "bad token!"}).status_code == 422
    assert user_client.post("/api/v1/discovery/sources", json={"kind": "workday", "token": "x"}).status_code == 422
    assert user_client.post("/api/v1/discovery/sources", json={"kind": "lever", "token": "globex"}).status_code == 201
    assert user_client.post("/api/v1/discovery/sources", json={"kind": "lever", "token": "globex"}).status_code == 409


def test_csv_import_saves_links_without_fetching(user_client, world):
    csv = b"url,company,role\nhttps://careers.example.com/1,Example Co,Analyst\nnot-a-url,Bad,Row\nhttps://careers.example.com/1,Example Co,Analyst\n"
    r = user_client.post("/api/v1/jobs/import-csv", files={"file": ("jobs.csv", csv, "text/csv")}).json()
    assert r["created"] == 1


def test_match_score_is_deterministic_explained_and_separate_from_credibility(user_client, world):
    put_profile(user_client)
    o = user_client.post("/api/v1/opportunities", json={"text": GOOD_TEXT}).json()
    m = user_client.post(f"/api/v1/opportunities/{o['id']}/match").json()
    keys = {b["key"]: b for b in m["breakdown"]}
    assert set(keys) == {"required_skills", "preferred_skills", "experience", "education", "location", "role", "completeness"}
    assert sum(b["weight"] for b in keys.values()) == 100
    assert keys["required_skills"]["score"] == 1.0  # Python, SQL, FastAPI all demonstrated
    assert m["score"] >= 75 and "not a prediction" in m["disclaimer"]
    assert user_client.post(f"/api/v1/opportunities/{o['id']}/match").json()["score"] == m["score"]  # deterministic
    assert "credibility" not in str(m["breakdown"]).lower()


def test_unknown_requirements_are_listed_not_scored_as_failures(user_client, world):
    put_profile(user_client)
    o = user_client.post("/api/v1/opportunities/manual", json={"company": "Vague Co", "role": "Associate"}).json()
    m = user_client.post(f"/api/v1/opportunities/{o['id']}/match").json()
    unknown = [b for b in m["breakdown"] if b["score"] is None]
    assert unknown and m["unknowns"]
    assert m["score"] > 0  # unknowns are excluded from the denominator, not zeroed


def test_skill_gap_buckets_and_learning_path_without_touching_the_profile(user_client, world):
    put_profile(user_client)
    o = user_client.post("/api/v1/opportunities", json={"text": "Globex is hiring a Platform Intern\nRequirements:\n- Python\n- Kubernetes\n- Terraform\n- Django\nLocation: Bengaluru\nSelection: interview"}).json()
    g = user_client.post(f"/api/v1/opportunities/{o['id']}/skill-gap").json()["skill_gap"]
    assert {x["skill"] for x in g["demonstrated"]} == {"Python"}
    assert {x["skill"] for x in g["partial"]} == {"Django"}  # related to Python/FastAPI, partial only
    assert {x["skill"] for x in g["not_demonstrated"]} == {"Kubernetes", "Terraform"}
    assert {x["skill"] for x in g["learning_path"]} == {"Kubernetes", "Terraform"} and all(x["project"] for x in g["learning_path"])
    assert "Kubernetes" not in {s["name"] for s in user_client.get("/api/v1/profile").json()["skills"]}  # never written back


def test_unconfirmed_skills_need_confirmation_and_do_not_count_as_demonstrated(user_client, world):
    put_profile(user_client, skills=[{"name": "Python"}, {"name": "Rust", "confirmed": False, "provenance": "resume_extracted"}])
    o = user_client.post("/api/v1/opportunities", json={"text": "Zed Corp is hiring a Systems Intern\nRequirements:\n- Rust\n- Python\nLocation: Pune\nSelection: interview"}).json()
    g = user_client.post(f"/api/v1/opportunities/{o['id']}/skill-gap").json()["skill_gap"]
    assert {x["skill"] for x in g["needs_confirmation"]} == {"Rust"} and {x["skill"] for x in g["demonstrated"]} == {"Python"}


def test_eligibility_questions_never_assume_sensitive_facts(user_client, world):
    put_profile(user_client)
    o = user_client.post("/api/v1/opportunities", json={"text": "Kite Corp is hiring an Analyst Trainee\nOpen to 2026 batch graduates. Visa sponsorship is not available. Requirements: SQL\nLocation: Pune\nSelection: interview"}).json()
    m = user_client.post(f"/api/v1/opportunities/{o['id']}/match").json()
    assert any("2026" in q for q in m["eligibility_questions"]) and any("authorisation" in q for q in m["eligibility_questions"])


def test_demo_text_is_flagged_and_never_mistaken_for_live_data(user_client, world):
    demo = user_client.post("/api/v1/opportunities", json={"text": "DEMO DATA — " + GOOD_TEXT}).json()
    live = user_client.post("/api/v1/opportunities", json={"text": GOOD_TEXT}).json()
    assert demo["is_demo"] is True and live["is_demo"] is False
