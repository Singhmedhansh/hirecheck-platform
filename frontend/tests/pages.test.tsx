import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import AgentPage from "@/app/(app)/agent/page";
import ApplicationsPage from "@/app/(app)/applications/page";
import ApprovalsPage from "@/app/(app)/approvals/page";
import OutreachPage from "@/app/(app)/outreach/page";
import ProfilePage from "@/app/(app)/profile/page";
import VerifyPage from "@/app/(app)/verify/page";
import { mockApi, renderWithProviders, router, setSearch } from "./helpers";

beforeEach(() => {
  router.push.mockClear();
  setSearch("");
});

const opp = {
  id: "o1", company: "Acme Robotics", role: "Backend Engineer Intern", employment_type: "internship", location: "Bengaluru", work_mode: "unknown", salary_text: "", deadline: "", description: "Acme Robotics is hiring a Backend Engineer Intern.",
  source_type: "user_text", source_url: "", application_url: "", ats: "", ats_board: "", recruiter_name: "", recruiter_email: "talent@acme.example", company_domain: "acme.example", required_skills: ["Python"], preferred_skills: [],
  is_demo: false, reviewed: false, last_checked_at: null, created_at: "2026-11-23T08:00:00Z", extraction_method: "deterministic", extraction_spans: { company_name: "Acme Robotics is hiring" }, warnings: [], latest: null, match_score: null,
};

const verification = {
  id: "v1", opportunity_id: "o1", score: 72, verdict: "Likely Legitimate", coverage_done: 5, coverage_total: 7, risk_level: "none", severe_override: false,
  checks: [{ code: "OFFICIAL_MATCH", label: "Official vacancy match", weight: 30, status: "PASS", detail: "Listed on the board." }], flags: [], evidence: [], recommendations: ["Check the careers page."],
  providers_used: { search: "not_configured" }, checked_at: "2026-11-23T08:00:00Z", automation_blocked: null, disclaimer: "Not a probability.",
};

describe("Verify page", () => {
  it("submits pasted text, then opens the extracted details for review before anything is checked", async () => {
    const m = mockApi([{ match: /\/opportunities\?limit/, body: [] }, { method: "POST", match: /\/opportunities$/, body: opp }]);
    renderWithProviders(<VerifyPage />);
    await userEvent.type(await screen.findByLabelText(/Message or job description/), "Acme Robotics is hiring a Backend Engineer Intern in Bengaluru. Requirements: Python.");
    await userEvent.click(screen.getByRole("button", { name: /Read this text/ }));
    await waitFor(() => expect(router.push).toHaveBeenCalledWith("/verify?opportunity=o1"));
    expect(m.sent("POST", /\/opportunities$/)[0].body).toMatchObject({ text: expect.stringContaining("Backend Engineer Intern") });
    expect(m.sent("POST", /verify/)).toHaveLength(0); // reading is not verifying
  });

  it("lets the user correct fields, then saves them and verifies in that order", async () => {
    setSearch("opportunity=o1");
    const m = mockApi([
      { match: /\/opportunities\?limit/, body: [opp] },
      { method: "GET", match: /\/opportunities\/o1\/verification/, status: 404, body: { detail: "not yet" } },
      { method: "PATCH", match: /\/opportunities\/o1$/, body: { ...opp, reviewed: true } },
      { method: "POST", match: /\/opportunities\/o1\/verify/, body: verification },
      { method: "GET", match: /\/opportunities\/o1$/, body: opp },
    ]);
    renderWithProviders(<VerifyPage />);
    expect(await screen.findByText(/Check the details before verifying/)).toBeInTheDocument();
    expect(screen.getByDisplayValue("Acme Robotics")).toBeInTheDocument();
    expect(screen.getByText(/Where each value came from/)).toBeInTheDocument();
    const company = screen.getByLabelText("Employer");
    await userEvent.clear(company);
    await userEvent.type(company, "Acme Robotics Pvt Ltd");
    await userEvent.click(screen.getByRole("button", { name: /Verify opportunity/ }));
    await waitFor(() => expect(m.sent("POST", /\/verify/)).toHaveLength(1));
    const order = m.calls.filter((c) => c.method !== "GET").map((c) => `${c.method} ${c.url.replace("/api/v1", "")}`);
    expect(order).toEqual(["PATCH /opportunities/o1", "POST /opportunities/o1/verify"]);
    expect(m.sent("PATCH", /o1$/)[0].body).toMatchObject({ company: "Acme Robotics Pvt Ltd", required_skills: ["Python"] });
  });

  it("validates the form before calling the API", async () => {
    setSearch("opportunity=o1");
    const m = mockApi([{ match: /\/opportunities\?limit/, body: [opp] }, { match: /\/verification/, status: 404, body: { detail: "x" } }, { method: "GET", match: /\/opportunities\/o1$/, body: opp }]);
    renderWithProviders(<VerifyPage />);
    const email = await screen.findByLabelText(/Recruiter email/);
    await userEvent.clear(email);
    await userEvent.type(email, "not-an-email");
    await userEvent.click(screen.getByRole("button", { name: /Verify opportunity/ }));
    expect(await screen.findByText(/Enter a valid email address/)).toBeInTheDocument();
    expect(m.sent("PATCH", /./)).toHaveLength(0);
  });

  it("shows the saved report with its coverage and a link to compare with the profile", async () => {
    setSearch("opportunity=o1");
    mockApi([{ match: /\/opportunities\?limit/, body: [opp] }, { match: /\/verification/, body: verification }, { method: "GET", match: /\/opportunities\/o1$/, body: { ...opp, reviewed: true } }]);
    renderWithProviders(<VerifyPage />);
    expect(await screen.findByText("Likely Legitimate", { selector: "h2" })).toBeInTheDocument();
    expect(screen.getByText("5 of 7 checks completed")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Compare with my profile/ })).toBeInTheDocument();
  });

  it("shows a helpful fallback when a link cannot be read", async () => {
    mockApi([{ match: /\/opportunities\?limit/, body: [] }, { method: "POST", match: /ingest-url/, status: 422, body: { detail: { message: "LinkedIn does not allow automated access.", fallback: "Paste the job description text instead." } } }]);
    renderWithProviders(<VerifyPage />);
    await userEvent.click(await screen.findByRole("tab", { name: "Enter a link" }));
    await userEvent.type(screen.getByLabelText(/Link to the job posting/), "https://www.linkedin.com/jobs/view/1");
    await userEvent.click(screen.getByRole("button", { name: /Read this page/ }));
    expect(await screen.findByText("Paste the job description text instead.")).toBeInTheDocument();
  });
});

const profile = {
  id: "p1", full_name: "Asha Rao", preferred_name: "", email: "asha@example.com", phone: "", city: "Bengaluru", country: "India", headline: "", summary: "", linkedin_url: "", github_url: "", portfolio_url: "", other_links: [],
  target_roles: [], job_types: [], preferred_locations: [], work_modes: [], industries: [], experience_level: "", salary_expectation: "", work_authorization: "",
  educations: [], experiences: [], projects: [], achievements: [], completeness: 40, missing: ["Skills"],
  skills: [{ id: "s1", name: "Python", category: "language", level: "", evidence: "", provenance: "user_entered", confirmed: true }, { id: "s2", name: "Rust", category: "language", level: "", evidence: "", provenance: "resume_extracted", confirmed: false }],
};

describe("Profile editor", () => {
  it("flags imported items as needing confirmation and saves the user's confirmation", async () => {
    const m = mockApi([{ method: "GET", match: /\/profile$/, body: profile }, { method: "PUT", match: /\/profile$/, handler: (i) => JSON.parse(String(i.body)) }]);
    renderWithProviders(<ProfilePage />);
    expect(await screen.findByText(/1 item\(s\) are not confirmed yet/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: "Skills and achievements" }));
    expect(screen.getByText("Needs your confirmation")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save profile" })).toBeDisabled();
    const rustRow = screen.getByDisplayValue("Rust").closest("div")!;
    await userEvent.click(within(rustRow.parentElement!).getByRole("checkbox", { name: "Confirmed" }));
    await userEvent.click(screen.getByRole("button", { name: "Save profile" }));
    await waitFor(() => expect(m.sent("PUT", /profile/)).toHaveLength(1));
    const saved = m.sent("PUT", /profile/)[0].body as { skills: { name: string; confirmed: boolean }[] };
    expect(saved.skills.find((s) => s.name === "Rust")?.confirmed).toBe(true);
  });

  it("shows an error state with a retry when the profile cannot load", async () => {
    mockApi([{ match: /\/profile$/, status: 500, body: { detail: "boom" } }]);
    renderWithProviders(<ProfilePage />);
    expect(await screen.findByRole("alert")).toHaveTextContent(/Something went wrong/);
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });
});

const draft = (over = {}) => ({
  id: "d1", opportunity_id: "o1", recipient: "talent@acme.example", recipient_source: "Recruiter address in the job listing", subject: "Application for Backend Engineer Intern — Asha Rao", body: "Hello,\n\nI am applying.", tone: "professional",
  attachments: [], status: "DRAFT", provider: "", error: "", generated_by: "template", sent_at: null, created_at: "2026-11-23T08:00:00Z", updated_at: "2026-11-23T08:00:00Z", status_note: "Draft. Nothing has been sent.", ...over,
});
const outreachRoutes = (d: object) => [
  { match: /\/opportunities\?limit/, body: [opp] }, { match: /\/resumes/, body: [] }, { match: /\/cover-letters/, body: [] },
  { method: "GET", match: /\/outreach\/drafts$/, body: { drafts: [d], sent_today: 0, daily_limit: 5 } }, { method: "GET", match: /\/outreach\/drafts\/d1$/, body: d },
  { match: /\/outreach\/connections/, body: { gmail_available: false, connections: [], mailto: true, daily_limit: 5, sent_today: 0 } },
];

describe("Outreach approval and send", () => {
  it("never sends on its own: a draft is shown as not sent until the user confirms that exact email", async () => {
    setSearch("opportunity=o1&draft=d1");
    const m = mockApi([...outreachRoutes(draft()), { method: "POST", match: /approve-and-send/, body: draft({ status: "SENT", status_note: "Sent." }) }]);
    renderWithProviders(<OutreachPage />);
    expect(await screen.findByText("Draft. Nothing has been sent.")).toBeInTheDocument();
    expect(m.sent("POST", /approve-and-send/)).toHaveLength(0);
    await userEvent.click(screen.getByRole("button", { name: /Approve and send/ }));
    const dialog = await screen.findByRole("dialog", { name: "Confirm sending" });
    expect(dialog).toHaveTextContent("talent@acme.example");
    expect(dialog).toHaveTextContent("Recruiter address in the job listing");
    expect(dialog).toHaveTextContent(/approves this one email only/);
    expect(m.sent("POST", /approve-and-send/)).toHaveLength(0); // opening the dialog is still not sending
    await userEvent.click(within(dialog).getByRole("button", { name: "Approve and send" }));
    await waitFor(() => expect(m.sent("POST", /approve-and-send/)).toHaveLength(1));
    expect(m.sent("POST", /approve-and-send/)[0].body).toEqual({ acknowledge_risk: false });
  });

  it("labels a mailto hand-off as not sent", async () => {
    setSearch("opportunity=o1&draft=d1");
    mockApi(outreachRoutes(draft({ status: "DRAFT_OPENED_NOT_SENT", status_note: "Not sent — finish sending in your email app." })));
    renderWithProviders(<OutreachPage />);
    expect(await screen.findAllByText(/Not sent — finish sending in your email app/)).not.toHaveLength(0);
    expect(screen.queryByText("Sent.")).not.toBeInTheDocument();
  });

  it("shows the failure reason and keeps the draft editable", async () => {
    setSearch("opportunity=o1&draft=d1");
    mockApi(outreachRoutes(draft({ status: "FAILED", error: "Gmail refused to send.", status_note: "Not sent. The draft is kept so you can try again." })));
    renderWithProviders(<OutreachPage />);
    expect(await screen.findByText(/Gmail refused to send\./)).toBeInTheDocument();
    expect(screen.getByLabelText("Subject")).toBeEnabled();
  });

  it("locks a sent email and offers reconciliation for an unknown status", async () => {
    setSearch("opportunity=o1&draft=d1");
    mockApi(outreachRoutes(draft({ status: "SEND_STATUS_UNKNOWN", status_note: "Send status unknown. Check your Sent folder, then record the outcome." })));
    renderWithProviders(<OutreachPage />);
    expect(await screen.findByRole("button", { name: "It was sent" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "It was not sent" })).toBeInTheDocument();
    expect(screen.getByLabelText("Subject")).toBeDisabled();
    expect(screen.queryByRole("button", { name: /Approve and send/ })).not.toBeInTheDocument();
  });

  it("asks for explicit risk acknowledgement when the server says the opportunity is risky", async () => {
    setSearch("opportunity=o1&draft=d1");
    const m = mockApi([...outreachRoutes(draft()), { method: "POST", match: /approve-and-send/, status: 409, body: { detail: "This opportunity has serious risk signals. Review the verification report." } }]);
    renderWithProviders(<OutreachPage />);
    await userEvent.click(await screen.findByRole("button", { name: /Approve and send/ }));
    const dialog = await screen.findByRole("dialog");
    await userEvent.click(within(dialog).getByRole("button", { name: "Approve and send" }));
    const ack = await within(dialog).findByRole("checkbox", { name: /serious risk signals/ });
    expect(within(dialog).getByRole("button", { name: "Approve and send" })).toBeDisabled();
    await userEvent.click(ack);
    expect(within(dialog).getByRole("button", { name: "Approve and send" })).toBeEnabled();
    expect(m.sent("POST", /approve-and-send/)).toHaveLength(1);
  });
});

const run = (over = {}) => ({
  id: "r1", status: "RUNNING", stage: "Processing 1 of 2", progress: 40, settings: {}, summary: {}, error: "", cancel_requested: false, started_at: "2026-11-23T08:00:00Z", completed_at: null, created_at: "2026-11-23T08:00:00Z",
  items: [
    { id: "i1", opportunity_id: "o1", title: "Backend Engineer Intern at Acme Robotics", outcome: "prepared", error: "", steps: [{ step: "discover", status: "ok", detail: "Found via greenhouse", at: "" }, { step: "verify", status: "ok", detail: "Mixed evidence (coverage 5/7)", at: "" }] },
    { id: "i2", opportunity_id: "o2", title: "Data Entry Intern at Scam Co", outcome: "excluded_risk", error: "", steps: [{ step: "gate", status: "excluded", detail: "Serious risk signals were found. Left in your manual-review list; nothing was prepared.", at: "" }] },
  ], ...over,
});
const settings = { agent: { roles: [], locations: [], work_modes: [], job_types: [], min_match: 60, min_credibility: 60, min_coverage: 50, max_opportunities: 10, prepare_only: true, include_saved_sources: true, use_search: true }, daily_email_limit: 5, locked: { require_approval_to_send: true, require_approval_to_submit: true }, max_opportunities_ceiling: 10 };

describe("Agent page", () => {
  it("shows live progress per opportunity, and held-back items with the reason", async () => {
    const m = mockApi([{ match: /\/settings$/, body: settings }, { method: "GET", match: /\/agent\/runs$/, body: [run()] }, { method: "GET", match: /\/agent\/runs\/r1$/, body: run() }, { method: "POST", match: /cancel/, body: { message: "ok" } }]);
    renderWithProviders(<AgentPage />);
    expect(await screen.findByText("Processing 1 of 2")).toBeInTheDocument();
    expect(await screen.findByText("Backend Engineer Intern at Acme Robotics")).toBeInTheDocument();
    expect(screen.getByText(/Held back for risk or thin evidence/)).toBeInTheDocument();
    expect(screen.getByText(/nothing was prepared/)).toBeInTheDocument();
    expect(screen.getByRole("meter", { name: "Run progress" })).toHaveAttribute("aria-valuenow", "40");
    expect(screen.getByText(/cannot be switched off here/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Cancel run/ }));
    await waitFor(() => expect(m.sent("POST", /cancel/)).toHaveLength(1));
  });

  it("points to the approval queue when a run is waiting for the user", async () => {
    mockApi([{ match: /\/settings$/, body: settings }, { match: /\/agent\/runs$/, body: [run({ status: "AWAITING_APPROVAL", stage: "Waiting for your approval", progress: 100, summary: { prepared: 1, queued: 2, excluded_risk: 1 } })] }, { match: /\/agent\/runs\/r1$/, body: run({ status: "AWAITING_APPROVAL", stage: "Waiting for your approval", progress: 100, summary: { prepared: 1, queued: 2, excluded_risk: 1 } }) }]);
    renderWithProviders(<AgentPage />);
    expect(await screen.findByRole("link", { name: /Review what was prepared/ })).toHaveAttribute("href", "/approvals");
    expect(screen.getByRole("button", { name: /Start agent run/ })).toBeInTheDocument();
  });

  it("starts a run when asked", async () => {
    const m = mockApi([{ match: /\/settings$/, body: settings }, { method: "GET", match: /\/agent\/runs$/, body: [] }, { method: "POST", match: /\/agent\/runs$/, body: run({ status: "PENDING" }) }]);
    renderWithProviders(<AgentPage />);
    await userEvent.click(await screen.findByRole("button", { name: /Start agent run/ }));
    await waitFor(() => expect(m.sent("POST", /\/agent\/runs$/)).toHaveLength(1));
  });
});

const approvals = [
  { id: "a1", kind: "SEND_EMAIL", status: "PENDING", title: "Email talent@acme.example about Backend Engineer Intern at Acme Robotics", application_id: "app1", opportunity_id: "o1", email_draft_id: "d1", agent_run_id: "r1", result: {}, created_at: "2026-11-23T08:00:00Z", decided_at: null, executed_at: null,
    payload: { to: "talent@acme.example", source: "Recruiter address stated in the job listing", subject: "Application for Backend Engineer Intern", body: "Hello, I am applying.", attachments: ["Resume (PDF)", "Cover letter (PDF)"], note: "Attachments are included only after you review and export them." } },
  { id: "a2", kind: "OPEN_HANDOFF", status: "PENDING", title: "Open the official application for Backend Engineer Intern at Acme Robotics", application_id: "app1", opportunity_id: "o1", email_draft_id: null, agent_run_id: "r1", result: {}, created_at: "2026-11-23T08:00:00Z", decided_at: null, executed_at: null,
    payload: { url: "https://acme.example/careers/backend-intern", company: "Acme Robotics", role: "Backend Engineer Intern", note: "You submit it yourself, then confirm in HireCheck." } },
];

describe("Approval queue", () => {
  it("shows the exact recipient, subject, files and destination for each action", async () => {
    mockApi([{ match: /\/approvals/, body: approvals }]);
    renderWithProviders(<ApprovalsPage />);
    expect(await screen.findByText("talent@acme.example", { selector: "dd" })).toBeInTheDocument();
    expect(screen.getByText("Recruiter address stated in the job listing")).toBeInTheDocument();
    expect(screen.getByText("Resume (PDF), Cover letter (PDF)")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /acme\.example\/careers\/backend-intern/ })).toHaveAttribute("rel", expect.stringContaining("noopener"));
  });

  it("approves exactly one item per click and rejects without side effects", async () => {
    const m = mockApi([{ method: "GET", match: /\/approvals/, body: approvals }, { method: "POST", match: /\/approvals\/a1\/approve/, body: { ...approvals[0], status: "EXECUTED", result: { email_status: "SENT" } } }, { method: "POST", match: /\/approvals\/a2\/reject/, body: { ...approvals[1], status: "REJECTED" } }]);
    renderWithProviders(<ApprovalsPage />);
    const cards = await screen.findAllByRole("heading", { level: 2 });
    expect(cards).toHaveLength(2);
    expect(screen.getByRole("button", { name: "Approve and send" })).toBeDisabled(); // until the user confirms the content
    await userEvent.click(screen.getByRole("checkbox", { name: /everything in them is true/ }));
    await userEvent.click(screen.getByRole("button", { name: "Approve and send" }));
    await waitFor(() => expect(m.sent("POST", /approve/)).toHaveLength(1));
    expect(m.sent("POST", /approve/)[0].url).toContain("/approvals/a1/approve");
    expect(m.sent("POST", /\/approvals\/a2/)).toHaveLength(0);
    const rejects = screen.getAllByRole("button", { name: "Reject" });
    await userEvent.click(rejects[1]);
    await waitFor(() => expect(m.sent("POST", /a2\/reject/)).toHaveLength(1));
  });

  it("explains when the server blocks an approval and requires acknowledging risk", async () => {
    mockApi([{ method: "GET", match: /\/approvals/, body: [approvals[1]] }, { method: "POST", match: /approve/, status: 409, body: { detail: "Blocked: The evidence is insufficient or shows significant concerns. Review the verification report. Nothing was done." } }]);
    renderWithProviders(<ApprovalsPage />);
    await userEvent.click(await screen.findByRole("button", { name: "Approve and open the official page" }));
    expect((await screen.findAllByText(/Nothing was done/)).length).toBeGreaterThan(0);
    const box = screen.getByRole("checkbox", { name: /understand the risk/ });
    expect(screen.getByRole("button", { name: "Approve and open the official page" })).toBeDisabled();
    await userEvent.click(box);
    expect(screen.getByRole("button", { name: "Approve and open the official page" })).toBeEnabled();
  });

  it("shows a friendly empty state", async () => {
    mockApi([{ match: /\/approvals/, body: [] }]);
    renderWithProviders(<ApprovalsPage />);
    expect(await screen.findByText("Nothing is waiting for approval")).toBeInTheDocument();
  });
});

const app = (over = {}) => ({
  id: "app1", opportunity_id: "o1", company: "Acme Robotics", role: "Backend Engineer Intern", location: "Bengaluru", source: "greenhouse", status: "HANDOFF_READY", submission_mode: "handoff", external_id: "", official_url: "https://acme.example/careers/1",
  resume_version_id: "rv1", cover_letter_id: "cl1", email_draft_id: null, credibility_score: 72, credibility_verdict: "Likely Legitimate", match_score: 81, applied_at: null, followup_at: null, notes: "", updated_at: "2026-11-23T08:00:00Z", created_at: "2026-11-23T08:00:00Z",
  status_note: "Prepared. You still need to submit on the employer's site, then confirm here.", answers: { needs_your_confirmation: ["Only you can answer work authorisation."] }, timeline: [{ actor: "user", event: "handoff_ready", detail: "https://acme.example/careers/1", at: "2026-11-23T08:00:00Z" }], approvals: [], ...over,
});

describe("Application tracker", () => {
  it("keeps handed-off and submitted applications in separate columns and states", async () => {
    mockApi([{ method: "GET", match: /\/applications$/, body: { applications: [app(), app({ id: "app2", role: "Data Analyst", status: "SUBMITTED", submission_mode: "api", external_id: "gh-77", status_note: "Submitted through the employer's job-board API." })], statuses: [] } }]);
    renderWithProviders(<ApplicationsPage />);
    const ready = await screen.findByRole("region", { name: "Ready" });
    const applied = screen.getByRole("region", { name: "Applied" });
    expect(within(ready).getByText("Backend Engineer Intern")).toBeInTheDocument();
    expect(within(ready).getByText("Handoff ready")).toBeInTheDocument();
    expect(within(applied).queryByText("Backend Engineer Intern")).not.toBeInTheDocument();
    expect(within(applied).getByText("Data Analyst")).toBeInTheDocument();
    expect(within(applied).getByText("Submitted")).toBeInTheDocument();
  });

  it("asks the user to confirm a hand-off themselves and records it", async () => {
    const m = mockApi([
      { method: "GET", match: /\/applications$/, body: { applications: [app()], statuses: [] } },
      { method: "GET", match: /\/applications\/app1$/, body: app() },
      { method: "POST", match: /confirm-submitted/, body: app({ status: "USER_CONFIRMED_SUBMITTED" }) },
    ]);
    renderWithProviders(<ApplicationsPage />);
    await userEvent.click(await screen.findByRole("button", { name: /Backend Engineer Intern/ }));
    expect(await screen.findByText("Finish on the employer’s site")).toBeInTheDocument();
    expect(screen.getByText(/Only you can answer work authorisation/)).toBeInTheDocument();
    expect(screen.getByText(/still need to submit on the employer's site/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "I submitted it" }));
    await waitFor(() => expect(m.sent("POST", /confirm-submitted/)).toHaveLength(1));
  });

  it("does not offer system-controlled statuses in the manual status menu", async () => {
    mockApi([{ method: "GET", match: /\/applications$/, body: { applications: [app({ status: "PREPARATION_READY" })], statuses: [] } }, { method: "GET", match: /\/applications\/app1$/, body: app({ status: "PREPARATION_READY" }) }]);
    renderWithProviders(<ApplicationsPage />);
    await userEvent.click(await screen.findByRole("button", { name: /Backend Engineer Intern/ }));
    const select = await screen.findByLabelText("Status");
    const options = within(select).getAllByRole("option").map((o) => o.textContent);
    expect(options).not.toContain("Submitted");
    expect(options).not.toContain("Handoff ready");
    expect(options).toContain("User confirmed submitted");
  });

  it("shows an empty state that points to discovery", async () => {
    mockApi([{ match: /\/applications$/, body: { applications: [], statuses: [] } }]);
    renderWithProviders(<ApplicationsPage />);
    expect(await screen.findByText("No applications tracked")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Discover jobs" })).toHaveAttribute("href", "/discover");
  });
});

void vi;
