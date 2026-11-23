import { vi } from "vitest";

export const router = { push: vi.fn(), replace: vi.fn(), back: vi.fn(), refresh: vi.fn(), prefetch: vi.fn() };
let search = new URLSearchParams();
let pathname = "/dashboard";
export const setSearch = (q: string) => { search = new URLSearchParams(q); };
export const setPathname = (p: string) => { pathname = p; };
export const getSearch = () => search;
export const getPathname = () => pathname;
