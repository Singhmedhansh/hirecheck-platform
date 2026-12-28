import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import ApplyPage from "@/app/(app)/apply/page";
import { mockApi, renderWithProviders, setSearch } from "./helpers";

const draft = { id: "d1", opportunity_id: "o1", recipient: "careers@acme.example", recipient_source: "Published on the employer's website", subject: "Application for Intern - Asha Rao", body: "Dear Hiring Team,", tone: "professional", attachments: [{ type: "resume", id: "r1" }], status: "DRAFT", provider: "", error: "", generated_by: "template", sent_at: null, created_at: "", updated_at: "", status_note: "" };
const prepared = { draft, contacts: [{ email: "careers@acme.example", kind: "hiring", source: "Published on the employer's website", source_url: "" }], skills: ["Python"], sender: "resend", sender_address: "apply@hc.example",
  resume: { id: "r1", warnings: [], content: { header: { name: "Asha Rao", email: "", phone: "", location: "", links: [] }, headline: "", summary: "", skills: [], experience: [], projects: [], education: [], achievements: [] } } };
const routes = (p: object = prepared) => [
  { match: /\/opportunities\?limit/, body: [{ id: "o1", role: "Intern", company: "Acme", latest: null }] },
  { method: "POST", match: /applications\/prepare/, body: p },
  { method: "PUT", match: /\/outreach\/drafts\/d1$/, body: draft },
  { method: "POST", match: /send-application/, body: { ...draft, status: "SENT" } },
];

describe("Apply by email", () => {
  it("prepares without sending, and sends the edited text once only after the user confirms it", async () => {
    setSearch("opportunity=o1");
    const m = mockApi(routes());
    renderWithProviders(<ApplyPage />);
    await userEvent.click(await screen.findByRole("button", { name: /Prepare my application/ }));
    const send = await screen.findByRole("button", { name: /Approve and send application/ });
    expect(send).toBeDisabled();
    expect(m.sent("POST", /send-application/)).toHaveLength(0);
    await userEvent.type(screen.getByLabelText("Message"), " Hi");
    await userEvent.click(screen.getByRole("checkbox", { name: /everything in them is true/ }));
    await userEvent.click(send);
    expect(await screen.findByText("Open the tracker")).toBeInTheDocument();
    expect(m.sent("PUT", /drafts\/d1/)[0].body).toMatchObject({ body: "Dear Hiring Team, Hi", recipient: "careers@acme.example" });
    await waitFor(() => expect(m.sent("POST", /send-application/)).toHaveLength(1));
  });

  it("does not invent an address when none is published", async () => {
    setSearch("opportunity=o1");
    mockApi(routes({ ...prepared, contacts: [], draft: { ...draft, recipient: "", recipient_source: "" } }));
    renderWithProviders(<ApplyPage />);
    await userEvent.click(await screen.findByRole("button", { name: /Prepare my application/ }));
    expect(await screen.findByText("No published hiring address was found")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("checkbox", { name: /everything in them is true/ }));
    expect(screen.getByRole("button", { name: /Approve and send application/ })).toBeDisabled();
  });
});
