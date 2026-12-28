import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import Home from "@/app/page";
import { NAV } from "@/components/AppShell";
import { PageGuide } from "@/components/PageGuide";
import { GUIDES } from "@/lib/guides";
import { renderWithProviders } from "./helpers";

describe("Landing page and walkthroughs", () => {
  it("covers every feature in the app menu, with a link and its steps", () => {
    renderWithProviders(<Home />);
    const covered = GUIDES.map((g) => g.href);
    for (const n of NAV) if (!["/dashboard", "/settings"].includes(n.href)) expect(covered).toContain(n.href);
    for (const g of GUIDES) {
      expect(screen.getByRole("heading", { name: g.title })).toBeInTheDocument();
      expect(screen.getByRole("link", { name: g.screen })).toHaveAttribute("href", `#${g.id}`);
      for (const s of g.steps) expect(screen.getAllByRole("button", { name: new RegExp(s.title) }).length).toBeGreaterThan(0);
    }
  });

  it("opens the walkthrough on a page and jumps to the step the viewer picks", async () => {
    renderWithProviders(<PageGuide id="tracker" />);
    await userEvent.click(screen.getByRole("button", { name: "Watch how this page works" }));
    const step = await screen.findByRole("button", { name: /Set a follow-up date/ });
    await userEvent.click(step);
    expect(step).toHaveAttribute("aria-current", "step");
    expect(screen.getByText("Step 3 of 3")).toBeInTheDocument();
  });
});
