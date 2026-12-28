import pytest

from app.rules.risk_rules import RiskFlagResult
from app.providers.search.base import SearchResult
from app.services.verification.engine import (
    NA, PASS, CONCERN, FAIL, UNKNOWN, V_CONCERNS, V_INSUFFICIENT, V_MIXED, V_STRONG, V_WEAK, WEIGHTS,
    CheckResult, OpportunityInput, automation_blocked, compute_score, verify_opportunity,
)
from tests.helpers import FakeDns, GH_JOBS, ats_client, deps, html_page, search_router, web


def C(code, status):
    return CheckResult(code, status, "x")


def all_checks(**over):
    base = {k: PASS for k in WEIGHTS}
    base.update(over)
    return [C(k, v) for k, v in base.items()]


# ---------------- documented scoring ----------------
def test_weights_match_the_spec():
    assert WEIGHTS == {"OFFICIAL_MATCH": 30, "EMPLOYER_IDENTITY": 20, "CONTACT_CONSISTENCY": 15, "DETAIL_CONSISTENCY": 15, "REPUTATION": 10, "COMPLETENESS": 10, "PROCESS_RISK": 0}
    assert sum(WEIGHTS.values()) == 100


def test_all_pass_is_100_and_strong():
    score, verdict, done, total, risk, severe = compute_score(all_checks(), [])
    assert (score, verdict, done, total, severe) == (100.0, V_STRONG, 7, 7, False)


def test_concern_counts_half_and_fail_counts_zero():
    s, *_ = compute_score(all_checks(OFFICIAL_MATCH=CONCERN, EMPLOYER_IDENTITY=FAIL), [])
    assert s == 100 - 15 - 20  # 30*0.5 lost, 20 lost


def test_unknown_is_not_fail_and_not_free_points():
    a, *_ = compute_score(all_checks(REPUTATION=UNKNOWN), [])
    b, *_ = compute_score(all_checks(REPUTATION=FAIL), [])
    assert a == b == 90.0  # earns nothing either way ...
    _, _, done_a, total_a, *_ = compute_score(all_checks(REPUTATION=UNKNOWN), [])
    _, _, done_b, total_b, *_ = compute_score(all_checks(REPUTATION=FAIL), [])
    assert (done_a, done_b) == (6, 7) and total_a == total_b == 7  # ... but coverage tells them apart


def test_not_applicable_leaves_the_denominator():
    s, _, done, total, *_ = compute_score(all_checks(CONTACT_CONSISTENCY=NA), [])
    assert s == 100.0 and total == 6 and done == 6


def test_missing_reviews_do_not_raise_the_score():
    unknown_rep, *_ = compute_score(all_checks(REPUTATION=UNKNOWN), [])
    assert unknown_rep < 100


def test_insufficient_evidence_abstains_with_no_number():
    checks = all_checks(**{k: UNKNOWN for k in ("OFFICIAL_MATCH", "EMPLOYER_IDENTITY", "CONTACT_CONSISTENCY", "DETAIL_CONSISTENCY", "REPUTATION")})
    score, verdict, done, *_ = compute_score(checks, [])
    assert score is None and verdict == V_INSUFFICIENT and done == 2


def test_low_known_weight_also_abstains():
    checks = [C("OFFICIAL_MATCH", UNKNOWN), C("EMPLOYER_IDENTITY", UNKNOWN), C("CONTACT_CONSISTENCY", UNKNOWN), C("DETAIL_CONSISTENCY", UNKNOWN), C("REPUTATION", PASS), C("COMPLETENESS", PASS), C("PROCESS_RISK", PASS)]
    assert compute_score(checks, [])[0] is None  # only 10+10 weight known


def test_a_listing_whose_checks_mostly_could_not_run_is_insufficient_not_concerning():
    # Web search was unavailable, so the official-source, detail and reputation checks are Unknown. What WAS checked
    # (identity) supports the employer. Unknown must not read as "High Risk".
    checks = [C("OFFICIAL_MATCH", UNKNOWN), C("EMPLOYER_IDENTITY", PASS), C("CONTACT_CONSISTENCY", NA), C("DETAIL_CONSISTENCY", UNKNOWN), C("REPUTATION", UNKNOWN), C("COMPLETENESS", CONCERN), C("PROCESS_RISK", PASS)]
    score, verdict, done, total, risk, _ = compute_score(checks, [])
    assert score is None and verdict == V_INSUFFICIENT and risk == "none" and (done, total) == (3, 6)


def test_a_real_contradiction_still_counts_even_when_little_else_could_be_checked():
    checks = [C("OFFICIAL_MATCH", UNKNOWN), C("EMPLOYER_IDENTITY", FAIL), C("CONTACT_CONSISTENCY", NA), C("DETAIL_CONSISTENCY", UNKNOWN), C("REPUTATION", UNKNOWN), C("COMPLETENESS", PASS), C("PROCESS_RISK", PASS)]
    score, verdict, *_ = compute_score(checks, [])
    assert score is not None and score < 40 and verdict == V_CONCERNS  # e.g. the employer's domain does not exist


def test_serious_risk_signals_still_say_concerns_when_the_evidence_is_thin():
    checks = [C("OFFICIAL_MATCH", UNKNOWN), C("EMPLOYER_IDENTITY", UNKNOWN), C("CONTACT_CONSISTENCY", NA), C("DETAIL_CONSISTENCY", UNKNOWN), C("REPUTATION", UNKNOWN), C("COMPLETENESS", CONCERN), C("PROCESS_RISK", FAIL)]
    flag = RiskFlagResult("AI_ADVANCE_PAYMENT", "high", "buy the kit", "x")
    score, verdict, _, _, risk, _ = compute_score(checks, [flag])
    assert score is None and verdict == V_CONCERNS and risk == "high"


@pytest.mark.parametrize("statuses,verdict", [
    ({}, V_STRONG),
    ({"OFFICIAL_MATCH": CONCERN, "EMPLOYER_IDENTITY": CONCERN, "REPUTATION": UNKNOWN}, V_MIXED),
    ({"OFFICIAL_MATCH": FAIL, "DETAIL_CONSISTENCY": UNKNOWN, "REPUTATION": UNKNOWN}, V_WEAK),
    ({"OFFICIAL_MATCH": FAIL, "EMPLOYER_IDENTITY": FAIL, "CONTACT_CONSISTENCY": FAIL}, V_CONCERNS),
])
def test_verdict_bands(statuses, verdict):
    assert compute_score(all_checks(**statuses), [])[1] == verdict


def test_severe_flag_overrides_a_high_score_for_safety():
    flag = RiskFlagResult("PAYMENT_TO_PERSONAL_ACCOUNT", "severe", "UPI", "x")
    score, verdict, _, _, risk, severe = compute_score(all_checks(), [flag])
    assert score == 100.0 and verdict == V_CONCERNS and risk == "severe" and severe


def test_automation_gate():
    assert automation_blocked(V_CONCERNS, "none", 90, 7, 7)
    assert automation_blocked(V_INSUFFICIENT, "none", None, 2, 7)
    assert automation_blocked(V_STRONG, "high", 90, 7, 7)
    assert automation_blocked(V_STRONG, "severe", 90, 7, 7)
    assert automation_blocked(V_MIXED, "none", 70, 6, 7) is None
    assert automation_blocked(V_MIXED, "none", 70, 6, 7, min_score=80)
    assert automation_blocked(V_MIXED, "none", 70, 2, 7, min_coverage_ratio=0.5)


# ---------------- engine with fixtures ----------------
def base_input(**kw):
    d = dict(company="Acme Robotics", role="Backend Engineer Intern", location="Bengaluru", description="Python SQL Docker. Interview and coding test. " * 8,
             raw_text="Backend Engineer Intern at Acme Robotics, Bengaluru. Apply on our careers page. Selection: coding test and interview.", application_url="https://boards.greenhouse.io/acme/jobs/111")
    d.update(kw)
    return OpportunityInput(**d)


async def test_official_ats_listing_passes_and_cites_evidence():
    rep = await verify_opportunity(base_input(), deps(ats_client=ats_client()))
    by = {c.code: c for c in rep.checks}
    assert by["OFFICIAL_MATCH"].status == PASS
    ev = [e for e in rep.evidence if e.check_code == "OFFICIAL_MATCH"]
    assert ev and ev[0].tier == 1 and ev[0].source_type == "ats_board" and ev[0].source_url
    assert by["DETAIL_CONSISTENCY"].status == PASS  # title + Bengaluru agree
    assert by["CONTACT_CONSISTENCY"].status == NA  # no recruiter email
    assert rep.coverage_total == 6


async def test_posting_missing_from_board_is_unknown_and_marked_expired():
    rep = await verify_opportunity(base_input(application_url="https://boards.greenhouse.io/acme/jobs/999"), deps(ats_client=ats_client()))
    assert {c.code: c for c in rep.checks}["OFFICIAL_MATCH"].status == UNKNOWN
    assert rep.availability == "expired"


async def test_no_sources_at_all_yields_insufficient_evidence():
    rep = await verify_opportunity(OpportunityInput(company="Nova Labs", role="Analyst", raw_text="Hiring an analyst."), deps())
    assert rep.verdict == V_INSUFFICIENT and rep.score is None
    assert all(c.status != FAIL for c in rep.checks if c.code != "COMPLETENESS")  # unknown, not fail


async def test_lookalike_recruiter_domain_fails_contact_check():
    site = web({"acme.com/": (200, "text/html", html_page("Acme Robotics", "Acme Robotics builds robots.")),
                "acme.com/careers": (200, "text/html", html_page("Careers", "Backend Engineer Intern - Bengaluru"))})
    o = base_input(application_url="https://acme.com/careers", company_domain="acme.com", recruiter_email="hr@acme-careers.com")
    rep = await verify_opportunity(o, deps(fetcher=site))
    by = {c.code: c for c in rep.checks}
    assert by["OFFICIAL_MATCH"].status == PASS
    assert by["CONTACT_CONSISTENCY"].status == FAIL and "imitation" in by["CONTACT_CONSISTENCY"].detail


async def test_matching_recruiter_domain_passes():
    site = web({"acme.com/": (200, "text/html", html_page("Acme Robotics", "Acme Robotics")), "acme.com/careers": (200, "text/html", html_page("Careers", "Backend Engineer Intern"))})
    o = base_input(application_url="https://acme.com/careers", company_domain="acme.com", recruiter_email="talent@acme.com")
    rep = await verify_opportunity(o, deps(fetcher=site))
    assert {c.code: c for c in rep.checks}["CONTACT_CONSISTENCY"].status == PASS


async def test_free_mail_recruiter_is_a_concern_and_flagged():
    o = base_input(recruiter_email="acme.hr@gmail.com")
    rep = await verify_opportunity(o, deps(ats_client=ats_client()))
    assert {c.code: c for c in rep.checks}["CONTACT_CONSISTENCY"].status == CONCERN
    assert any(f.rule_code == "RECRUITER_FREE_EMAIL" for f in rep.flags)


async def test_nonexistent_domain_fails_identity():
    o = OpportunityInput(company="Ghost Corp", role="Intern", company_domain="ghostcorp-jobs.com", raw_text="Ghost Corp internship. Pay fee.")
    rep = await verify_opportunity(o, deps(dns=FakeDns(a={"ghostcorp-jobs.com": []})))
    assert {c.code: c for c in rep.checks}["EMPLOYER_IDENTITY"].status == FAIL


async def test_dns_timeout_is_unknown_not_fail():
    o = OpportunityInput(company="Acme", role="Intern", company_domain="acme.com", raw_text="x" * 40)
    rep = await verify_opportunity(o, deps(dns=FakeDns(a={"acme.com": None})))
    assert {c.code: c for c in rep.checks}["EMPLOYER_IDENTITY"].status == UNKNOWN


async def test_young_domain_is_only_a_concern_signal():
    import json
    from datetime import datetime, timedelta, timezone

    registered = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%dT00:00:00Z")
    site = web({"newco.io/": (200, "text/html", html_page("Newco", "Newco is a startup")), "rdap.org/domain/newco.io": (200, "application/rdap+json", json.dumps({"events": [{"eventAction": "registration", "eventDate": registered}]}))})
    o = OpportunityInput(company="Newco", role="Intern", company_domain="newco.io", raw_text="Newco hiring an intern. " * 5)
    rep = await verify_opportunity(o, deps(fetcher=site))
    ident = {c.code: c for c in rep.checks}["EMPLOYER_IDENTITY"]
    assert ident.status == CONCERN and "registered only about" in ident.detail
    assert any(e.source_type == "rdap" and e.tier == 4 and "Auxiliary" in e.finding for e in rep.evidence)


async def test_reputation_unknown_without_search_and_never_pass():
    rep = await verify_opportunity(base_input(), deps(ats_client=ats_client()))
    assert {c.code: c for c in rep.checks}["REPUTATION"].status == UNKNOWN


async def test_reputation_complaints_are_allegations_not_proof():
    res = [SearchResult("Acme Robotics scam alert", "https://forum.example.org/t/1", "Beware: fake Acme Robotics recruiter asking for fees", "fake")]
    rep = await verify_opportunity(base_input(), deps(ats_client=ats_client(), search=search_router(res)))
    rp = {c.code: c for c in rep.checks}["REPUTATION"]
    assert rp.status == UNKNOWN  # one uncorroborated complaint is inconclusive
    assert [e for e in rep.evidence if e.check_code == "REPUTATION"][0].tier == 4


async def test_search_failure_degrades_to_unknown_with_message():
    rep = await verify_opportunity(base_input(), deps(ats_client=ats_client(), search=search_router(fail="rate_limited")))
    assert {c.code: c for c in rep.checks}["REPUTATION"].status == UNKNOWN


async def test_every_risk_flag_becomes_evidence_and_scam_text_is_flagged_severe():
    o = OpportunityInput(company="Acme", role="Intern", raw_text="Pay Rs 1500 registration to UPI id acme.hr@ybl. Selection guaranteed, no interview.", description="")
    rep = await verify_opportunity(o, deps())
    assert rep.risk_level == "severe" and rep.verdict == V_CONCERNS
    risk = {c.code: c for c in rep.checks}["PROCESS_RISK"]
    assert risk.status == FAIL and len(risk.evidence) == len(rep.flags)


async def test_official_fee_in_official_notice_is_not_flagged_as_scam():
    notice = html_page("Notifications", "Junior Assistant posts. Application fee Rs 200 payable online. Apply for Junior Assistant.")
    site = web({"wssb.example.org/": (200, "text/html", html_page("State Board", "State Board")), "wssb.example.org/careers": (200, "text/html", notice)})
    o = OpportunityInput(company="State Board", role="Junior Assistant", company_domain="wssb.example.org", application_url="https://wssb.example.org/careers",
                         raw_text="Junior Assistant posts. Application fee Rs 200 payable online through the official portal.", description="")
    rep = await verify_opportunity(o, deps(fetcher=site))
    assert rep.risk_level == "none"
    assert any(f.rule_code == "OFFICIAL_FEE_CONSISTENT" and f.severity == "info" for f in rep.flags)


async def test_recommendations_are_present_and_plain():
    rep = await verify_opportunity(OpportunityInput(company="X", role="Y", raw_text="Pay fee to UPI id a@ybl please"), deps())
    assert rep.recommendations and any("Do not pay" in r for r in rep.recommendations)


async def test_opened_careers_page_without_the_role_is_unknown_with_an_accurate_message():
    site = web({"acme.com/": (200, "text/html", html_page("Acme Robotics", "Acme Robotics")), "acme.com/careers": (200, "text/html", html_page("Careers", "Sales Manager - Delhi"))})
    o = base_input(application_url="https://acme.com/careers", company_domain="acme.com")
    rep = await verify_opportunity(o, deps(fetcher=site))
    off = {c.code: c for c in rep.checks}["OFFICIAL_MATCH"]
    assert off.status == UNKNOWN and "opened, but this role was not found" in off.detail and "does not mean the role is fake" in off.detail


async def test_a_real_listing_on_an_unrelated_board_does_not_verify_the_claimed_employer():
    report = await verify_opportunity(base_input(company="Nimbus Data Research"), deps(ats_client=ats_client()))
    official = next(check for check in report.checks if check.code == "OFFICIAL_MATCH")
    assert official.status == CONCERN and "does not match" in official.detail.lower()
    assert report.verdict != V_STRONG


async def test_search_snippet_is_only_a_lead_when_the_page_cannot_be_verified():
    result = SearchResult("Backend Engineer Intern", "https://acme.com/jobs/123", "Acme Robotics is hiring a Backend Engineer Intern", "fake")
    report = await verify_opportunity(base_input(application_url=""), deps(search=search_router([result])))
    official = next(check for check in report.checks if check.code == "OFFICIAL_MATCH")
    assert official.status == UNKNOWN and official.evidence[0].supports is None
    assert report.verdict != V_STRONG


async def test_search_can_verify_a_job_when_the_original_page_is_accessible():
    result = SearchResult("Backend Engineer Intern", "https://acme.com/jobs/123", "Acme Robotics is hiring a Backend Engineer Intern", "fake")
    site = web({"acme.com/jobs/123": (200, "text/html", html_page("Backend Engineer Intern", "Backend Engineer Intern at Acme Robotics, Bengaluru"))})
    report = await verify_opportunity(base_input(application_url=""), deps(fetcher=site, search=search_router([result])))
    official = next(check for check in report.checks if check.code == "OFFICIAL_MATCH")
    assert official.status == PASS
    assert official.evidence[0].source_type == "official_career_page"


async def test_non_html_content_cannot_confirm_a_careers_listing():
    fake_page = html_page("Careers", "Backend Engineer Intern - Bengaluru")
    site = web({"acme.com/careers": (200, "application/json", fake_page)})
    report = await verify_opportunity(base_input(application_url="https://acme.com/careers"), deps(fetcher=site))
    official = next(check for check in report.checks if check.code == "OFFICIAL_MATCH")
    assert official.status != PASS


def test_strong_verdict_requires_a_confirmed_listing():
    score, verdict, *_ = compute_score(all_checks(OFFICIAL_MATCH=CONCERN), [])
    assert score == 85.0 and verdict == V_MIXED


async def test_manually_added_payment_request_is_checked_alongside_the_original_text():
    report = await verify_opportunity(base_input(description="Pay Rs 1500 registration to UPI id acme.hr@ybl. Selection guaranteed, no interview."), deps(ats_client=ats_client()))
    assert report.risk_level == "severe" and report.verdict == V_CONCERNS


def test_verified_vacancy_with_unconfirmed_details_has_a_clear_verdict():
    checks = all_checks(EMPLOYER_IDENTITY=UNKNOWN, CONTACT_CONSISTENCY=NA, DETAIL_CONSISTENCY=UNKNOWN, REPUTATION=UNKNOWN)
    score, verdict, done, total, risk, _ = compute_score(checks, [])
    assert 40 <= score < 60
    assert verdict == "Likely Legitimate"
    assert automation_blocked(verdict, risk, score, done, total) is None


def test_flag_names_are_plain_words():
    from app.services.verification.engine import flag_names

    flags = [RiskFlagResult("PAYMENT_TO_PERSONAL_ACCOUNT", "severe", "UPI", "x"), RiskFlagResult("AI_ADVANCE_PAYMENT", "high", "pay", "x")]
    assert flag_names(flags) == "payment to personal account, advance payment"
