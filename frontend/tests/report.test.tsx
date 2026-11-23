import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { VerificationReport } from "@/components/verification/Report";
import type { Verification } from "@/lib/types";
import { fmtDate, parseApiDate, statusTone, timeAgo, verdictTone } from "@/lib/utils";

const base: Verification = {
  id: "v1", opportunity_id: "o1", score: 72, verdict: "Mixed evidence — proceed carefully", coverage_done: 5, coverage_total: 7, risk_level: "none", severe_override: false,
  checks: [
    { code: "OFFICIAL_MATCH", label: "Official vacancy match", weight: 30, status: "PASS", detail: "Listed on the employer board." },
    { code: "REPUTATION", label: "Independent reputation evidence", weight: 10, status: "UNKNOWN", detail: "No search provider is configured." },
    { code: "PROCESS_RISK", label: "Recruitment-process risk", weight: 0, status: "PASS", detail: "No payment signals in the text." },
  ],
  flags: [], recommendations: ["Open the employer’s own careers page."], providers_used: { search: "not_configured" }, checked_at: "2026-11-23T08:00:00Z", automation_blocked: null,
  evidence: [{ id: "e1", check_code: "OFFICIAL_MATCH", source_url: "https://boards.greenhouse.io/acme/jobs/1", source_domain: "greenhouse.io", title: "Greenhouse board: Backend Intern", source_type: "ats_board", tier: 1, excerpt: "Work on Python services", finding: "The role appears on the board.", supports: true, fetch_status: "ok", retrieved_at: "2026-11-23T08:00:00Z" }],
  disclaimer: "This is an evidence-support score, not a probability that the job is genuine or fake.",
};

describe("VerificationReport", () => {
  it("always shows coverage next to the score and the not-a-probability caveat", () => {
    render(<VerificationReport v={base} />);
    expect(screen.getByText("5 of 7 checks completed")).toBeInTheDocument();
    expect(screen.getByText("72")).toBeInTheDocument();
    expect(screen.getAllByText(/not a probability/i).length).toBeGreaterThan(0);
  });

  it("shows a dash, not a number, when there is insufficient evidence", () => {
    render(<VerificationReport v={{ ...base, score: null, verdict: "Insufficient evidence", coverage_done: 2 }} />);
    expect(screen.getByText("—")).toBeInTheDocument();
    expect(screen.getByText(/No score is shown because too few checks/i)).toBeInTheDocument();
    expect(screen.getByText(/not a sign the job is fake/i)).toBeInTheDocument();
  });

  it("labels unknown checks as Unknown and never as contradicted", () => {
    render(<VerificationReport v={base} />);
    const row = screen.getByText("Independent reputation evidence").closest("li")!;
    expect(within(row).getByText("Unknown")).toBeInTheDocument();
    expect(within(row).queryByText("Contradicted")).not.toBeInTheDocument();
  });

  it("renders each evidence item with its tier, source link and safe link attributes", () => {
    render(<VerificationReport v={base} />);
    expect(screen.getByText(/Tier 1 · Official source/)).toBeInTheDocument();
    const link = screen.getByRole("link", { name: /greenhouse\.io/ });
    expect(link).toHaveAttribute("href", "https://boards.greenhouse.io/acme/jobs/1");
    expect(link).toHaveAttribute("rel", expect.stringContaining("noopener"));
    expect(link).toHaveAttribute("target", "_blank");
  });

  it("surfaces severe risk with an explicit warning, the matched words and a heuristic label", () => {
    const v: Verification = {
      ...base, score: 100, verdict: "Significant concerns", risk_level: "severe", severe_override: true, automation_blocked: "Serious risk signals were found.",
      flags: [{ rule_code: "PAYMENT_TO_PERSONAL_ACCOUNT", severity: "severe", matched_text: "UPI ID hrdesk123@ybl", explanation: "Genuine employers do not collect payments this way.", heuristic: true }],
    };
    render(<VerificationReport v={v} />);
    expect(screen.getByRole("alert")).toHaveTextContent(/Do not pay anything/);
    expect(screen.getByText(/UPI ID hrdesk123@ybl/)).toBeInTheDocument();
    expect(screen.getByText("Heuristic")).toBeInTheDocument();
    expect(screen.getByText(/Held back from automatic preparation/)).toBeInTheDocument();
  });

  it("explains the evidence tiers: community reports are allegations", () => {
    const v = { ...base, evidence: [{ ...base.evidence[0], tier: 4, supports: false, check_code: "REPUTATION" }] };
    render(<VerificationReport v={{ ...v, checks: [...base.checks] }} />);
    expect(screen.getByText(/allegation, not proof/i)).toBeInTheDocument();
  });
});

describe("tones", () => {
  it("never colours insufficient evidence as a positive verdict", () => {
    expect(verdictTone("Insufficient evidence")).toBe("neutral");
    expect(verdictTone("Strong supporting evidence found")).toBe("good");
    expect(verdictTone("Strong supporting evidence found", "severe")).toBe("risk");
  });
  it("keeps handoff separate from submitted", () => {
    expect(statusTone("HANDOFF_READY")).toBe("blue");
    expect(statusTone("SUBMITTED")).toBe("good");
    expect(statusTone("USER_CONFIRMED_SUBMITTED")).toBe("good");
    expect(statusTone("HIGH_RISK")).toBe("risk");
  });
});


describe("API timestamps", () => {
  it("reads zone-less timestamps as UTC, not local time", () => {
    expect(parseApiDate("2026-11-23T09:00:00").toISOString()).toBe("2026-11-23T09:00:00.000Z");
    expect(parseApiDate("2026-11-23T09:00:00Z").toISOString()).toBe("2026-11-23T09:00:00.000Z");
    expect(parseApiDate("2026-11-23T14:30:00+05:30").toISOString()).toBe("2026-11-23T09:00:00.000Z");
  });
  it("shows a just-created record as just now regardless of the viewer's timezone", () => {
    const naive = new Date().toISOString().replace("Z", "");
    expect(timeAgo(naive)).toBe("just now");
    expect(fmtDate(null)).toBe("");
  });
});
