import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AppShell } from "@/components/AppShell";
import { ApiError, api } from "@/lib/api";
import { mockApi, renderWithProviders, router, setPathname } from "./helpers";


const user = { id: "u1", email: "asha@example.com", name: "Asha Rao", onboarding_step: 7, onboarding_completed_at: "2026-11-20T00:00:00Z" };


beforeEach(() => {
  router.push.mockClear();
  router.replace.mockClear();
  setPathname("/dashboard");
});


describe("api client", () => {
  it("sends the CSRF header and JSON on writes, and same-origin /api/v1 paths", async () => {
    const m = mockApi([{ method: "POST", match: "/auth/login", body: { ok: 1 } }]);
    await api.post("/auth/login", { email: "a@b.co", password: "x" });
    expect(m.calls[0].url).toBe("/api/v1/auth/login");
    expect(m.calls[0].headers["X-Requested-With"]).toBe("hirecheck");
    expect(m.calls[0].headers["Content-Type"]).toBe("application/json");
  });


  it("turns API errors into readable messages with the fallback hint", async () => {
    mockApi([{ match: "/opportunities/ingest-url", status: 422, body: { detail: { message: "LinkedIn blocks automation.", code: "portal_blocked", fallback: "Paste the text instead." } } }]);
    const e = (await api.post("/opportunities/ingest-url", { url: "x" }).catch((x) => x)) as ApiError;
    expect(e).toBeInstanceOf(ApiError);
    expect(e.message).toBe("LinkedIn blocks automation.");
    expect(e.fallback).toBe("Paste the text instead.");
  });


  it("reads FastAPI validation errors", async () => {
    mockApi([{ match: "/profile", status: 422, body: { detail: [{ loc: ["body", "email"], msg: "value is not a valid email" }] } }]);
    const e = (await api.put("/profile", {}).catch((x) => x)) as ApiError;
    expect(e.message).toContain("email");
  });


  it("reports an unreachable backend plainly", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("network"); }));
    const e = (await api.get("/health").catch((x) => x)) as ApiError;
    expect(e.status).toBe(0);
    expect(e.message).toMatch(/Could not reach HireCheck/);
  });
});


describe("AppShell", () => {
  it("shows every module in the navigation for a signed-in user, with the pending-approval count", async () => {
    mockApi([{ match: "/auth/me", body: user }, { match: "/approvals", body: [{ id: "a1" }, { id: "a2" }] }]);
    renderWithProviders(<AppShell><p>page body</p></AppShell>);
    await screen.findByText("page body");
    const nav = screen.getAllByRole("navigation", { name: "Main" })[0];
    for (const name of ["Overview", "Verify opportunity", "Discover jobs", "My profile", "Resume studio", "Recruiter outreach", "Application agent", "Approval queue", "Application tracker", "Settings"]) {
      expect(nav).toHaveTextContent(name);
    }
    expect(nav).toHaveTextContent("2");
    expect(screen.getByRole("link", { name: /Verify opportunity/ })).toHaveAttribute("href", "/verify");
    expect(screen.getAllByText("asha@example.com").length).toBeGreaterThan(0);
  });


  it("marks the current page", async () => {
    setPathname("/applications");
    mockApi([{ match: "/auth/me", body: user }, { match: "/approvals", body: [] }]);
    renderWithProviders(<AppShell><p>x</p></AppShell>);
    await screen.findByText("x");
    expect(screen.getByRole("link", { name: /Application tracker/ })).toHaveAttribute("aria-current", "page");
  });


  it("sends signed-out visitors to the sign-in page", async () => {
    mockApi([{ match: "/auth/me", status: 401, body: { detail: "Sign in to continue." } }, { match: "/approvals", status: 401, body: {} }]);
    renderWithProviders(<AppShell><p>secret</p></AppShell>);
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/login"));
    expect(screen.queryByText("secret")).not.toBeInTheDocument();
  });


  it("does not sign a user out because the server was slow to wake: a 503 is retried and the workspace opens", async () => {
    let n = 0;
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
      if (url.includes("/auth/me")) return ++n === 1 ? json(503, { detail: "starting" }) : json(200, user);
      return json(200, []);
    }));
    renderWithProviders(<AppShell><p>page body</p></AppShell>);
    await screen.findByText("page body", {}, { timeout: 6000 });
    expect(router.replace).not.toHaveBeenCalledWith("/login");
    expect(n).toBe(2);
  }, 12_000);


  it("keeps a signed-in user on the page and offers a retry when the server stays unreachable", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("network"); }));
      renderWithProviders(<AppShell><p>secret</p></AppShell>);
      await vi.advanceTimersByTimeAsync(70_000);
      expect(await screen.findByText(/could not reach its server/i)).toBeInTheDocument();
      expect(screen.getByText(/still signed in/i)).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /Try again/ })).toBeInTheDocument();
      expect(router.replace).not.toHaveBeenCalledWith("/login");
      expect(screen.queryByText("secret")).not.toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });


  it("sends users who have not finished onboarding to the wizard", async () => {
    mockApi([{ match: "/auth/me", body: { ...user, onboarding_completed_at: null, onboarding_step: 2 } }, { match: "/approvals", body: [] }]);
    renderWithProviders(<AppShell><p>x</p></AppShell>);
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/onboarding"));
  });


  it("goes back to the previous page when there is history", async () => {
    mockApi([{ match: "/auth/me", body: user }, { match: "/approvals", body: [] }]);
    window.history.pushState({}, "", "/earlier");
    renderWithProviders(<AppShell><p>x</p></AppShell>);
    await screen.findByText("x");
    await userEvent.click(screen.getByRole("button", { name: /Go back to the previous page/ }));
    expect(router.back).toHaveBeenCalled();
  });


  it("falls back to the overview when a page was opened directly", async () => {
    mockApi([{ match: "/auth/me", body: user }, { match: "/approvals", body: [] }]);
    vi.spyOn(window.history, "length", "get").mockReturnValue(1);
    renderWithProviders(<AppShell><p>x</p></AppShell>);
    await screen.findByText("x");
    await userEvent.click(screen.getByRole("button", { name: /Go back to the previous page/ }));
    expect(router.push).toHaveBeenCalledWith("/dashboard");
  });


  it("logs out and returns to sign-in", async () => {
    const m = mockApi([{ match: "/auth/me", body: user }, { match: "/approvals", body: [] }, { method: "POST", match: "/auth/logout", body: { message: "ok" } }]);
    renderWithProviders(<AppShell><p>x</p></AppShell>);
    await screen.findByText("x");
    await userEvent.click(screen.getAllByRole("button", { name: /Log out/ })[0]);
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/login"));
    expect(m.sent("POST", /auth\/logout/)).toHaveLength(1);
  });

  it("keeps the workspace open and lets the user retry when logout fails", async () => {
    const m = mockApi([{ match: "/auth/me", body: user }, { match: "/approvals", body: [] }, { method: "POST", match: "/auth/logout", status: 503, body: { detail: "Unavailable" } }]);
    renderWithProviders(<AppShell><p>workspace</p></AppShell>);
    await screen.findByText("workspace");
    const logout = screen.getByRole("button", { name: "Log out" });
    await userEvent.click(logout);
    expect(await screen.findByRole("alert")).toHaveTextContent(/could not confirm logout/i);
    expect(router.replace).not.toHaveBeenCalledWith("/login");
    expect(screen.getByText("workspace")).toBeInTheDocument();
    expect(logout).toBeEnabled();
    expect(m.sent("POST", /auth\/logout/)).toHaveLength(1);
  });
});
