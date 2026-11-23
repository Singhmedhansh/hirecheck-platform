import { QueryClient } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { vi } from "vitest";
import { Providers } from "@/components/Providers";

export { router, setPathname, setSearch } from "./nav";

type Route = { method?: string; match: RegExp | string; status?: number; body?: unknown; handler?: (init: RequestInit, url: string) => unknown };

/** A tiny fetch server: first matching route wins. Records every call so tests can assert on what was (not) sent. */
export function mockApi(routes: Route[]) {
  const calls: { method: string; url: string; body: unknown; headers: Record<string, string> }[] = [];
  const fn = vi.fn(async (input: RequestInfo | URL, init: RequestInit = {}) => {
    const url = String(input);
    const method = (init.method ?? "GET").toUpperCase();
    let body: unknown = undefined;
    if (typeof init.body === "string") { try { body = JSON.parse(init.body); } catch { body = init.body; } }
    calls.push({ method, url, body, headers: (init.headers ?? {}) as Record<string, string> });
    const r = routes.find((x) => (!x.method || x.method === method) && (typeof x.match === "string" ? url.includes(x.match) : x.match.test(url)));
    if (!r) return new Response(JSON.stringify({ detail: "no mock for " + method + " " + url }), { status: 404, headers: { "content-type": "application/json" } });
    const out = r.handler ? r.handler(init, url) : r.body;
    return new Response(JSON.stringify(out ?? {}), { status: r.status ?? 200, headers: { "content-type": "application/json" } });
  });
  vi.stubGlobal("fetch", fn);
  return { calls, fn, sent: (method: string, re: RegExp) => calls.filter((c) => c.method === method && re.test(c.url)) };
}

export function renderWithProviders(ui: ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
  return render(<Providers client={qc}>{ui}</Providers>);
}
