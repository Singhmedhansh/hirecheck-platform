"""AI second opinion through the real API: stored, shown, honest when unavailable, and unable to change the score."""
import json

from app.providers.llm.base import BaseProvider, ProviderError
from app.providers.llm.router import LLMRouter
from tests.integration.conftest import GOOD_TEXT, world  # noqa: F401

SUBTLE_SCAM = (
    "Congratulations! You have been shortlisted for the Remote Data Entry Intern role at Infosys Digital Services. "
    "No interview is required. To begin, please purchase the company-approved laptop kit from our partner vendor "
    "(Rs 4,999, fully reimbursed with your first stipend). Reply on Telegram @infy_hrdesk to receive the vendor link."
)
QUOTE = "purchase the company-approved laptop kit from our partner vendor"


class Model(BaseProvider):
    """Answers the AI-review prompt with `review`; answers anything else (field extraction) with an empty object."""

    name = "groq"
    is_cloud = True

    def __init__(self, review=None, fail=None):
        super().__init__()
        self.review, self.fail, self.review_calls = review, fail, 0

    @property
    def configured(self):
        return True

    @property
    def default_model(self):
        return "test-model"

    async def _complete(self, *, system, prompt, model, json_mode):
        if "careful reviewer" not in system:
            return "{}"
        self.review_calls += 1
        if self.fail:
            raise ProviderError(self.fail)
        return json.dumps(self.review)


async def _nosleep(_):
    return None


def use_model(world, model):
    world["router"] = LLMRouter({"groq": model}, ["groq"], sleep=_nosleep)
    return model


def verify(c, text):
    o = c.post("/api/v1/opportunities", json={"text": text}).json()
    r = c.post(f"/api/v1/opportunities/{o['id']}/verify")
    assert r.status_code == 200, r.text
    return o, r.json()


def test_ai_signal_with_a_real_quote_appears_as_a_flag_and_is_stored(user_client, world):
    m = use_model(world, Model({"signals": [{"category": "advance_payment", "severity": "high", "quote": QUOTE, "why": "Asks you to buy equipment first."}], "reassuring": [], "summary": "The ad asks you to buy equipment before starting."}))
    o, v = verify(user_client, SUBTLE_SCAM)
    assert m.review_calls == 1
    ai = [f for f in v["flags"] if f["rule_code"].startswith("AI_")]
    assert [f["rule_code"] for f in ai] == ["AI_ADVANCE_PAYMENT"] and ai[0]["matched_text"] == QUOTE and ai[0]["heuristic"] is True
    assert v["risk_level"] == "high" and v["verdict"] == "Significant concerns"
    assert v["ai_review"]["status"] == "ok" and v["ai_review"]["provider"] == "groq" and v["ai_review"]["model"] == "test-model"
    assert v["ai_review"]["summary"].startswith("The ad asks you to buy") and v["providers_used"]["ai"] == "groq:test-model"
    assert any("Do not pay" in r for r in v["recommendations"])
    # and it is what the page gets the next time it loads the report
    again = user_client.get(f"/api/v1/opportunities/{o['id']}/verification").json()
    assert again["ai_review"] == v["ai_review"] and any(f["rule_code"] == "AI_ADVANCE_PAYMENT" for f in again["flags"])


def test_a_quote_that_is_not_in_the_ad_never_reaches_the_report(user_client, world):
    use_model(world, Model({"signals": [{"category": "credentials_or_documents", "severity": "high", "quote": "send your Aadhaar and the OTP", "why": "invented"}], "summary": ""}))
    _, v = verify(user_client, SUBTLE_SCAM)
    assert not any(f["rule_code"].startswith("AI_") for f in v["flags"])
    assert v["ai_review"]["status"] == "ok" and v["ai_review"]["signals"] == [] and v["ai_review"]["dropped_unverifiable"] == 1


def test_the_ai_cannot_change_the_score_or_the_checks(user_client, world):
    use_model(world, Model({"signals": [], "summary": ""}))
    _, plain = verify(user_client, GOOD_TEXT)
    use_model(world, Model({"signals": [{"category": "vague_listing", "severity": "high", "quote": "Selection process: coding test and interview", "why": "x"}], "summary": ""}))
    _, flagged = verify(user_client, GOOD_TEXT)
    assert [f["rule_code"] for f in flagged["flags"] if f["rule_code"].startswith("AI_")] == ["AI_VAGUE_LISTING"]
    assert flagged["flags"][-1]["severity"] == "medium"  # a non-money category is capped at medium
    weighted = lambda v: {c["code"]: c["status"] for c in v["checks"] if c["weight"] > 0}  # noqa: E731
    assert weighted(plain) == weighted(flagged)  # every scored check is untouched
    assert plain["coverage_total"] == flagged["coverage_total"]


def test_no_ai_provider_means_a_plain_note_and_the_normal_report(user_client, world):
    # `world` has a router with no providers.
    _, v = verify(user_client, GOOD_TEXT)
    assert v["ai_review"]["status"] == "degraded" and "built-in rules" in v["ai_review"]["note"]
    assert v["providers_used"]["ai"] == "degraded" and v["verdict"]


def test_a_failing_model_never_breaks_verification(user_client, world):
    use_model(world, Model(fail="server"))
    _, v = verify(user_client, SUBTLE_SCAM)
    assert v["ai_review"]["status"] == "degraded" and v["checks"] and v["recommendations"]


def test_rules_still_work_and_are_not_repeated_by_the_ai(user_client, world):
    scam = "Pay Rs 1500 registration fee to UPI ID hrdesk123@ybl today and share the OTP we send."
    use_model(world, Model({"signals": [{"category": "advance_payment", "severity": "high", "quote": "Pay Rs 1500 registration fee to UPI ID hrdesk123@ybl", "why": "fee"}], "summary": ""}))
    _, v = verify(user_client, scam)
    codes = [f["rule_code"] for f in v["flags"]]
    assert "PAYMENT_TO_PERSONAL_ACCOUNT" in codes and "SENSITIVE_CREDENTIAL_REQUEST" in codes
    assert "AI_ADVANCE_PAYMENT" not in codes  # the rule already reported that wording
    assert v["risk_level"] == "severe"


def test_history_and_other_users_are_unaffected(user_client, second_client, world):
    use_model(world, Model({"signals": [], "summary": ""}))
    o, v = verify(user_client, GOOD_TEXT)
    assert second_client.get(f"/api/v1/opportunities/{o['id']}/verification").status_code == 404
    assert user_client.get(f"/api/v1/opportunities/{o['id']}/history").json()[0]["id"] == v["id"]
