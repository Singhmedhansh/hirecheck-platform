"""Regression tests for false positives on GENUINE opportunities (docs/audit/PRODUCT_AUDIT.md, section "Root causes").

Each test encodes the correct behaviour. They were written and run BEFORE the engine was changed, and failed
on the pre-fix code (output kept in docs/audit/baseline_false_positives.txt). They must keep passing.
"""
import asyncio

import pytest

from app.providers.search.base import SearchResult
from app.rules.risk_rules import evaluate_rules, top_severity
from app.services.verification.domain import domain_matches_company
from app.services.verification.engine import CONCERN, FAIL, OpportunityInput, UNKNOWN, verify_opportunity
from tests.helpers import FakeDns, ats_client, deps, html_page, search_router, web


def run(coro):
    return asyncio.run(coro)


# ---- 1. warnings and negations are not requests -------------------------------------------------
@pytest.mark.parametrize("text", [
    "Software Engineer Intern at Acme. Beware of fraud: never share your OTP or password with anyone claiming to be from Acme.",
    "Acme never charges a registration fee or any payment at any stage of hiring. Apply only at acme.com/careers.",
    "Applying does not guarantee selection. We will contact shortlisted candidates only.",
    "We do not ask candidates to pay any security deposit or training fee. Do not send money to anyone.",
    "Acme will never ask you to install any app such as AnyDesk or TeamViewer during hiring.",
])
def test_anti_scam_warnings_are_not_scored_as_scam_requests(text):
    flags = evaluate_rules(text)
    assert top_severity(flags) in ("none", "low"), [(f.rule_code, f.severity) for f in flags]


@pytest.mark.parametrize("text,code", [
    ("Pay Rs. 2,500 registration fee to UPI id hr.acme@ybl to confirm your seat.", "PAYMENT_TO_PERSONAL_ACCOUNT"),
    ("Registration fee of Rs 1500 is required before the interview.", "UPFRONT_FEE_REQUESTED"),
    ("Selection is guaranteed after you pay the kit amount.", "GUARANTEED_SELECTION"),
    ("Please share your OTP to verify your application.", "SENSITIVE_CREDENTIAL_REQUEST"),
    ("Install AnyDesk so our HR can complete your onboarding.", "REMOTE_ACCESS_OR_APP_INSTALL"),
])
def test_real_scam_requests_are_still_flagged(text, code):
    assert code in {f.rule_code for f in evaluate_rules(text)}


# ---- 2. employer identity: abbreviations and legal names ----------------------------------------
@pytest.mark.parametrize("domain,company", [
    ("tcs.com", "Tata Consultancy Services"),
    ("ibm.com", "International Business Machines"),
    ("sbi.co.in", "State Bank of India"),
])
def test_domain_matches_legal_name_of_abbreviated_employer(domain, company):
    assert domain_matches_company(domain, company)


def test_acronym_alone_does_not_approve_an_unrelated_domain():
    assert not domain_matches_company("tcs-hiring.in", "Tata Consultancy Services")
    assert not domain_matches_company("ibm-jobs.xyz", "International Business Machines")


# ---- 3. reputation: impersonation warnings and lone allegations are not employer fraud ----------
def _company_input():
    return OpportunityInput(
        company="Acme Robotics", role="Backend Engineer Intern", location="Bengaluru", description="Python, SQL, Docker. " * 15,
        raw_text="Acme Robotics is hiring a Backend Engineer Intern in Bengaluru.", company_domain="acme-robotics.example",
        application_url="https://boards.greenhouse.io/acme/jobs/111", ats="greenhouse", ats_board="acme", external_id="111",
        mentions_selection_process=True,
    )


def _site():
    return web({
        "acme-robotics.example/": (200, "text/html", html_page("Acme Robotics", "Acme Robotics builds warehouse robots.")),
        "rdap.org/*": (404, "application/json", "{}"),
    })


def _rep(results):
    rep = run(verify_opportunity(_company_input(), deps(fetcher=_site(), search=search_router(results), dns=FakeDns(), ats_client=ats_client())))
    return rep, {c.code: c for c in rep.checks}


def test_a_company_warning_about_fake_job_offers_does_not_count_against_the_company():
    results = [
        SearchResult("Beware of fake Acme Robotics job offers", "https://news-one.example/acme-fake-offers", "Acme Robotics warns candidates that fraudulent recruiters are sending fake offer letters using its name.", "fake"),
        SearchResult("Acme Robotics fraud alert: recruitment scam impersonating the company", "https://news-two.example/alert", "Scammers impersonate Acme Robotics HR; the company says it never charges fees.", "fake"),
    ]
    rep, by = _rep(results)
    assert by["REPUTATION"].status != CONCERN and by["REPUTATION"].status != FAIL
    assert rep.verdict not in ("High Risk", "Caution Required")


def test_a_single_uncorroborated_complaint_is_inconclusive_not_adverse():
    results = [SearchResult("Acme Robotics review", "https://forum.example/t/1", "I think Acme Robotics is a scam, they rejected me after the interview.", "fake")]
    _, by = _rep(results)
    assert by["REPUTATION"].status == UNKNOWN


def test_syndicated_copies_of_one_allegation_count_once():
    text = "Anonymous user claims Acme Robotics cheated candidates out of money."
    results = [SearchResult("Acme Robotics scam claim", f"https://copy{i}.example/post", text, "fake") for i in range(4)]
    _, by = _rep(results)
    assert by["REPUTATION"].status != CONCERN  # four copies of one anonymous claim are one allegation


# ---- 4. a thin but otherwise unremarkable listing is not a "fail" -------------------------------
def test_a_short_listing_is_not_marked_fail_for_completeness():
    o = OpportunityInput(company="Acme Robotics", role="Backend Engineer Intern", raw_text="Acme Robotics hiring Backend Engineer Intern. Apply on the careers page.")
    rep = run(verify_opportunity(o, deps()))
    assert {c.code: c for c in rep.checks}["COMPLETENESS"].status != FAIL


# ---- 5. closed vacancies are "expired", not "suspicious" ---------------------------------------
def test_a_closed_posting_on_a_real_board_reads_expired_not_suspicious():
    o = _company_input()
    o.external_id = "999"
    o.application_url = "https://boards.greenhouse.io/acme/jobs/999"
    rep = run(verify_opportunity(o, deps(fetcher=_site(), search=search_router([]), dns=FakeDns(), ats_client=ats_client())))
    assert rep.verdict == "Expired or Unavailable Opportunity"
    assert rep.availability == "expired"


# ---- 6. a technical failure is never a fraud verdict --------------------------------------------
def test_all_external_providers_failing_gives_incomplete_not_fraud():
    o = OpportunityInput(company="Acme Robotics", role="Backend Engineer Intern", location="Bengaluru", raw_text="Acme Robotics hiring Backend Engineer Intern in Bengaluru.", company_domain="acme-robotics.example")
    rep = run(verify_opportunity(o, deps(fetcher=web({}), search=search_router(fail="server"), dns=FakeDns(a={"acme-robotics.example": None}))))
    assert rep.verdict in ("Insufficient Evidence",), rep.verdict
    assert rep.risk_level == "none"


# ---- 7. three separate dimensions and the six-verdict vocabulary --------------------------------
def test_report_carries_credibility_risk_and_coverage_separately():
    rep, _ = _rep([])
    assert hasattr(rep, "risk_score") and hasattr(rep, "coverage_pct")
    assert 0 <= rep.coverage_pct <= 100 and 0 <= rep.risk_score <= 100


def test_verdict_vocabulary():
    from app.services.verification import engine

    assert {engine.V_STRONG, engine.V_MIXED, engine.V_INSUFFICIENT, engine.V_WEAK, engine.V_CONCERNS, engine.V_EXPIRED} == {
        "Strongly Supported", "Likely Legitimate", "Insufficient Evidence", "Caution Required", "High Risk", "Expired or Unavailable Opportunity",
    }
