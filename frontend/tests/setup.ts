import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

// Registered here (not in a helper) so it is in place before any page module imports next/navigation.
vi.mock("next/navigation", async () => {
  const nav = await import("./nav");
  return { useRouter: () => nav.router, usePathname: () => nav.getPathname(), useSearchParams: () => nav.getSearch() };
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

// jsdom has no ResizeObserver (Recharts needs it) or matchMedia.
class RO {
  observe() {}
  unobserve() {}
  disconnect() {}
}
vi.stubGlobal("ResizeObserver", RO);
window.scrollTo = vi.fn() as unknown as typeof window.scrollTo;
window.matchMedia = window.matchMedia ?? ((q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, onchange: null, dispatchEvent: () => false }));
