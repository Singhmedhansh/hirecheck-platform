import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export const cn = (...v: ClassValue[]) => twMerge(clsx(v));

/** The API stores UTC but SQLite returns timestamps with no zone marker; a bare string would be read as local time. */
export function parseApiDate(iso: string): Date {
  return new Date(/(?:[zZ]|[+-]\d{2}:?\d{2})$/.test(iso) ? iso : `${iso}Z`);
}

export function fmtDate(iso: string | null | undefined, withTime = false): string {
  if (!iso) return "";
  const d = parseApiDate(iso);
  if (Number.isNaN(d.getTime())) return "";
  return d.toLocaleString("en-IN", withTime ? { day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit" } : { day: "numeric", month: "short", year: "numeric" });
}

export function timeAgo(iso: string | null | undefined): string {
  if (!iso) return "";
  const s = Math.max(0, (Date.now() - parseApiDate(iso).getTime()) / 1000);
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  if (s < 86400 * 14) return `${Math.floor(s / 86400)} d ago`;
  return fmtDate(iso);
}

export const csv = (s: string): string[] => s.split(",").map((x) => x.trim()).filter(Boolean);

export type Tone = "good" | "warn" | "orange" | "risk" | "neutral" | "blue";

export const toneClass: Record<Tone, string> = {
  good: "bg-good-soft text-good",
  warn: "bg-warn-soft text-warn",
  orange: "bg-orange-soft text-orange",
  risk: "bg-risk-soft text-risk",
  neutral: "bg-neutral-soft text-neutral",
  blue: "bg-blue-soft text-blue",
};

/** Rows saved before the verdict vocabulary changed still carry the old strings. */
const LEGACY_VERDICTS: Record<string, string> = {
  "Strong supporting evidence found": "Strongly Supported",
  "Mixed evidence — proceed carefully": "Likely Legitimate",
  "Limited evidence — verify independently": "Likely Legitimate",
  "Weak or conflicting evidence": "Caution Required",
  "Significant concerns": "High Risk",
  "Insufficient evidence": "Insufficient Evidence",
};
export const normalizeVerdict = (v: string | undefined | null): string => (v ? LEGACY_VERDICTS[v] ?? v : "");

/** Verdict → tone. Insufficient evidence is deliberately neutral, never green. */
export function verdictTone(verdict: string | undefined | null, risk?: string): Tone {
  if (risk === "severe" || risk === "high") return "risk";
  switch (normalizeVerdict(verdict)) {
    case "Strongly Supported": return "good";
    case "Likely Legitimate": return "good";
    case "Caution Required": return "orange";
    case "High Risk": return "risk";
    // Incomplete or expired is never alarming: blue/neutral, not red.
    case "Expired or Unavailable Opportunity": return "blue";
    default: return "neutral";
  }
}

export function statusTone(status: string): Tone {
  if (["SUBMITTED", "EMAILED", "USER_CONFIRMED_SUBMITTED", "OFFER", "PASS", "SENT", "EXECUTED"].includes(status)) return "good";
  if (["INTERVIEW", "HANDOFF_READY", "PREPARATION_READY", "MATCHED", "APPROVED"].includes(status)) return "blue";
  if (["AWAITING_APPROVAL", "NEEDS_REVIEW", "CONCERN", "PENDING", "DRAFT_OPENED_NOT_SENT", "SEND_STATUS_UNKNOWN"].includes(status)) return "warn";
  if (["HIGH_RISK", "FAILED", "FAIL", "REJECTED", "CANCELLED", "WITHDRAWN"].includes(status)) return "risk";
  return "neutral";
}

export const pretty = (s: string): string => s.replace(/_/g, " ").toLowerCase().replace(/^\w/, (c) => c.toUpperCase());
