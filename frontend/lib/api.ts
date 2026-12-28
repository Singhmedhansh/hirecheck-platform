/** Thin fetch wrapper. All calls are same-origin (proxied to the API). Errors carry a message safe to show. */

export class ApiError extends Error {
  status: number;
  detail: unknown;
  fallback?: string;
  constructor(status: number, message: string, detail?: unknown, fallback?: string) {
    super(message);
    this.status = status;
    this.detail = detail;
    this.fallback = fallback;
  }
}

function messageFrom(detail: unknown, status: number): { message: string; fallback?: string } {
  if (typeof detail === "string") return { message: detail };
  if (detail && typeof detail === "object") {
    const d = detail as { message?: string; fallback?: string };
    if (d.message) return { message: d.message, fallback: d.fallback };
  }
  if (Array.isArray(detail) && detail.length) {
    // FastAPI validation errors: [{loc, msg}]
    const first = detail[0] as { loc?: unknown[]; msg?: string };
    const field = Array.isArray(first.loc) ? String(first.loc[first.loc.length - 1]) : "";
    return { message: field ? `${field}: ${first.msg ?? "is not valid"}` : (first.msg ?? "Check the form and try again.") };
  }
  if (status === 401) return { message: "Sign in to continue." };
  if (status === 429) return { message: "Too many requests. Wait a moment and try again." };
  if (status >= 500) return { message: "Something went wrong on our side. Try again." };
  return { message: "That did not work. Try again." };
}

type Method = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";

async function request<T>(method: Method, path: string, body?: unknown, form?: FormData): Promise<T> {
  const headers: Record<string, string> = { "X-Requested-With": "hirecheck" };
  let payload: BodyInit | undefined;
  if (form) payload = form;
  else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  let res: Response;
  try {
    res = await fetch(`/api/v1${path}`, { method, headers, body: payload, credentials: "same-origin", cache: "no-store" });
  } catch {
    throw new ApiError(0, "Could not reach HireCheck. Check your internet connection and try again in a minute.");
  }
  if (res.status === 204) return undefined as T;
  const ctype = res.headers.get("content-type") ?? "";
  const data = ctype.includes("application/json") ? await res.json().catch(() => null) : null;
  if (!res.ok) {
    const { message, fallback } = messageFrom((data as { detail?: unknown } | null)?.detail, res.status);
    throw new ApiError(res.status, message, (data as { detail?: unknown } | null)?.detail, fallback);
  }
  return data as T;
}

export const api = {
  get: <T,>(path: string) => request<T>("GET", path),
  post: <T,>(path: string, body?: unknown) => request<T>("POST", path, body ?? {}),
  put: <T,>(path: string, body?: unknown) => request<T>("PUT", path, body ?? {}),
  patch: <T,>(path: string, body?: unknown) => request<T>("PATCH", path, body ?? {}),
  del: <T,>(path: string, body?: unknown) => request<T>("DELETE", path, body),
  upload: <T,>(path: string, file: File) => {
    const f = new FormData();
    f.append("file", file);
    return request<T>("POST", path, undefined, f);
  },
};

export const errorText = (e: unknown): string => (e instanceof ApiError ? e.message : e instanceof Error ? e.message : "Something went wrong.");
