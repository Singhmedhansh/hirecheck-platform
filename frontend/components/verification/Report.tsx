"use client";

import { AlertTriangle, CheckCircle2, CircleHelp, ExternalLink, MinusCircle, ShieldAlert, XCircle } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Check, Evidence, Verification } from "@/lib/types";
import { fmtDate, normalizeVerdict, pretty, statusTone, verdictTone } from "@/lib/utils";
import { Badge, Card, Meter, Notice, SectionTitle } from "../ui";

const TIER: Record<number, string> = {
  1: "Tier 1 · Official source",
  2: "Tier 2 · Authoritative corroboration",
  3: "Tier 3 · Independent secondary source",
  4: "Tier 4 · Community report (an allegation, not proof)",
  5: "Tier 5 · From the submitted text (unverified)",
};
const STATUS_LABEL: Record<Check["status"], string> = { PASS: "Supported", CONCERN: "Concern", FAIL: "Contradicted", UNKNOWN: "Unknown", NOT_APPLICABLE: "Not applicable" };

function StatusIcon({ s }: { s: Check["status"] }) {
  const c = "size-4 shrink-0";
  if (s === "PASS") return <CheckCircle2 className={`${c} text-good`} aria-hidden />;
  if (s === "CONCERN") return <AlertTriangle className={`${c} text-warn`} aria-hidden />;
  if (s === "FAIL") return <XCircle className={`${c} text-risk`} aria-hidden />;
  if (s === "UNKNOWN") return <CircleHelp className={`${c} text-neutral`} aria-hidden />;
  return <MinusCircle className={`${c} text-neutral`} aria-hidden />;
}

const earned = (c: Check) => (c.status === "PASS" ? c.weight : c.status === "CONCERN" ? c.weight / 2 : 0);

function ScoreChart({ checks }: { checks: Check[] }) {
  const rows = checks.filter((c) => c.weight > 0 && c.status !== "NOT_APPLICABLE").map((c) => ({ name: c.label, earned: earned(c), rest: c.weight - earned(c), status: c.status }));
  if (!rows.length) return null;
  const color = (s: string) => (s === "PASS" ? "#0f766e" : s === "CONCERN" ? "#b9770e" : s === "FAIL" ? "#b42318" : "#9aa8b8");
  return (
    <div>
      <div className="h-[230px] w-full" role="img" aria-label={"Points earned per check: " + rows.map((r) => `${r.name} ${r.earned} of ${r.earned + r.rest}`).join("; ")}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} layout="vertical" margin={{ left: 8, right: 16, top: 4, bottom: 4 }} barSize={14}>
            <CartesianGrid horizontal={false} stroke="#e6ecf2" />
            <XAxis type="number" domain={[0, 30]} tick={{ fontSize: 11, fill: "#54657a" }} tickLine={false} axisLine={false} />
            <YAxis type="category" dataKey="name" width={150} tick={{ fontSize: 12, fill: "#0f1b2d" }} tickLine={false} axisLine={false} />
            <Tooltip cursor={{ fill: "#f0f4f8" }} formatter={(v, name) => [`${v} pts`, name === "earned" ? "Supported by evidence" : "Not shown"]} />
            <Bar dataKey="earned" stackId="a" radius={[3, 0, 0, 3]}>
              {rows.map((r) => <Cell key={r.name} fill={color(r.status)} />)}
            </Bar>
            <Bar dataKey="rest" stackId="a" fill="#e6ecf2" radius={[0, 3, 3, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <p className="mt-1 text-[12.5px] text-steel">Bar length is the check’s weight. The coloured part is how much of it the evidence supports. Grey is what could not be shown, which is not the same as a failure.</p>
    </div>
  );
}

function EvidenceCard({ e }: { e: Evidence }) {
  return (
    <li className="rounded-lg border border-line bg-surface p-4">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={e.tier <= 2 ? "good" : e.tier === 3 ? "blue" : e.tier === 4 ? "warn" : "neutral"}>{TIER[e.tier] ?? `Tier ${e.tier}`}</Badge>
        {e.supports === true && <Badge tone="good">Supports the claim</Badge>}
        {e.supports === false && <Badge tone="risk">Contradicts or raises doubt</Badge>}
        {e.fetch_status !== "ok" && <Badge tone="neutral">Fetch: {pretty(e.fetch_status)}</Badge>}
      </div>
      <p className="mt-2 font-medium">{e.title}</p>
      {e.finding && <p className="mt-1 text-[14.5px] text-ink/90">{e.finding}</p>}
      {e.excerpt && <blockquote className="mt-2 border-l-2 border-line-strong pl-3 font-mono text-[12.5px] break-words text-steel">{e.excerpt}</blockquote>}
      <p className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12.5px] text-steel">
        <span>{pretty(e.source_type)}</span>
        <span>Retrieved {fmtDate(e.retrieved_at, true)}</span>
        {e.source_url && (
          <a href={e.source_url} target="_blank" rel="noopener noreferrer nofollow" className="inline-flex items-center gap-1 text-blue underline underline-offset-2">
            {e.source_domain || "Open source"} <ExternalLink className="size-3" aria-hidden />
          </a>
        )}
      </p>
    </li>
  );
}

export function VerificationReport({ v }: { v: Verification }) {
  const tone = verdictTone(v.verdict, v.risk_level);
  const dot = { good: "bg-good", warn: "bg-warn", orange: "bg-orange", risk: "bg-risk", neutral: "bg-neutral", blue: "bg-blue" }[tone];
  const byCheck = v.checks.map((c) => ({ c, ev: v.evidence.filter((e) => e.check_code === c.code) })).filter((x) => x.ev.length);
  const serious = v.risk_level === "severe" || v.risk_level === "high";
  const listingFound = v.checks.some((check) => check.code === "OFFICIAL_MATCH" && check.status === "PASS");

  return (
    <div className="space-y-5">
      <Card>
        <div className="flex flex-wrap items-start justify-between gap-5">
          <div className="min-w-0 max-w-xl">
            <p className="flex items-center gap-2 text-[13px] font-medium text-steel">
              <span aria-hidden className={`size-2.5 rounded-full ${dot}`} /> Credibility assessment
            </p>
            <h2 className="mt-0.5 text-[26px] leading-tight font-semibold">{normalizeVerdict(v.verdict)}</h2>
            {v.explanation && <p className="mt-2 text-[15px] text-ink">{v.explanation}</p>}
            {v.availability === "expired" && <p className="mt-2 text-sm text-steel">This posting appears to be closed. That is different from being fake.</p>}
            <p className="mt-2 text-sm font-medium text-ink">
              {listingFound ? "Matching vacancy found" : "Vacancy still unconfirmed"}
            </p>
            <p className="mt-1 text-sm text-steel">
              {listingFound
                ? "Confirm who contacted you using the employer’s official contact details before sharing personal information."
                : "Look for the role on the employer’s careers site or ask the employer directly before proceeding."}
            </p>
            <p className="mt-2 text-[14.5px] text-steel">
              {v.score === null ? "No score is shown because too few checks could be completed. That is not a sign the job is fake." : "How much of what this listing claims is supported by the evidence below. This is not a probability that the job is genuine or fake."}
            </p>
          </div>
          <div className="text-right">
            <p className="text-[12.5px] text-steel">Credibility score</p>
            <p className="text-[44px] leading-none font-semibold tabular-nums">{v.score === null ? "—" : Math.round(v.score)}<span className="text-[18px] font-normal text-steel">{v.score === null ? "" : " / 100"}</span></p>
          </div>
        </div>
        <div className="mt-5 grid gap-4 sm:grid-cols-2">
          <div>
            <p className="mb-1.5 flex justify-between text-[13.5px]"><span className="font-medium">Evidence coverage</span><span>{v.coverage_done} of {v.coverage_total} checks completed</span></p>
            <Meter value={v.coverage_done} max={Math.max(v.coverage_total, 1)} tone="blue" label="Evidence coverage" />
          </div>
          <div className="flex flex-wrap items-center gap-2 text-[14px]">
            <span className="font-medium">Risk:</span>
            {typeof v.risk_score === "number" && <span className="tabular-nums">{v.risk_score} / 100</span>}
            <Badge tone={v.risk_level === "none" ? "good" : v.risk_level === "low" ? "warn" : "risk"}>{v.risk_level === "none" ? "None found in the text" : pretty(v.risk_level)}</Badge>
          </div>
        </div>
      </Card>

      {serious && (
        <Notice kind="error" title="Serious warning signs were found">
          Do not pay anything or share OTPs, passwords, bank details or identity documents. {v.severe_override && "A severe signal overrides the score for your safety."}
        </Notice>
      )}
      {v.automation_blocked && <Notice kind="warn" title="Held back from automatic preparation">{v.automation_blocked} HireCheck will not queue emails or applications for this opportunity without your explicit confirmation.</Notice>}

      {v.flags.length > 0 && (
        <Card>
          <SectionTitle hint="Each flag shows the exact words that triggered it. Flags are heuristic signals, not proof.">Risk signals in the text</SectionTitle>
          <ul className="space-y-3">
            {v.flags.map((f, i) => (
              <li key={`${f.rule_code}-${i}`} className="rounded-lg border border-line p-4">
                <div className="flex flex-wrap items-center gap-2">
                  <ShieldAlert className="size-4 text-steel" aria-hidden />
                  <p className="font-medium">{f.rule_code.startsWith("AI_") ? `AI: ${pretty(f.rule_code.slice(3)).toLowerCase()}` : pretty(f.rule_code)}</p>
                  <Badge tone={f.severity === "severe" || f.severity === "high" ? "risk" : f.severity === "medium" ? "orange" : f.severity === "info" ? "good" : "warn"}>{pretty(f.severity)}</Badge>
                  {f.heuristic && <Badge tone="neutral" title="An unverified signal from wording, not a confirmed fact.">Heuristic</Badge>}
                  {f.rule_code.startsWith("AI_") && <Badge tone="blue" title="Found by an AI model reading the text. The quoted words are checked to be in the text, but the judgement is the model’s.">AI-assisted</Badge>}
                </div>
                {f.matched_text && <blockquote className="mt-2 border-l-2 border-line-strong pl-3 font-mono text-[12.5px] break-words text-steel">“{f.matched_text}”</blockquote>}
                <p className="mt-2 text-[14.5px]">{f.explanation}</p>
              </li>
            ))}
          </ul>
        </Card>
      )}

      {v.ai_review?.status === "ok" && (v.ai_review.summary || v.ai_review.reassuring.length > 0) && (
        <Card>
          <SectionTitle hint="An AI model read the text as a second opinion. It cannot change the score, and every quote below was checked to appear in the text.">AI second opinion</SectionTitle>
          {v.ai_review.summary && <p className="text-[14.5px]">{v.ai_review.summary}</p>}
          {v.ai_review.reassuring.length > 0 && (
            <div className="mt-4">
              <p className="mb-2 text-[13.5px] font-semibold text-steel">Details that look ordinary</p>
              <ul className="space-y-2.5">
                {v.ai_review.reassuring.map((r, i) => (
                  <li key={i}>
                    <blockquote className="border-l-2 border-line-strong pl-3 font-mono text-[12.5px] break-words text-steel">“{r.quote}”</blockquote>
                    {r.why && <p className="mt-1 text-[14px]">{r.why}</p>}
                  </li>
                ))}
              </ul>
            </div>
          )}
          <p className="mt-4 text-[12.5px] text-steel">Written by {v.ai_review.provider} ({v.ai_review.model}). It can be wrong, so use it to decide what to check yourself.</p>
        </Card>
      )}
      {v.ai_review && v.ai_review.status !== "ok" && v.ai_review.note && <Notice kind="info" title="AI second opinion not available">{v.ai_review.note}</Notice>}

      <Card>
        <SectionTitle hint="Unknown means the check could not be completed with the sources available. It is never treated as a failure.">Checks</SectionTitle>
        <div className="grid gap-6 lg:grid-cols-[1fr_1fr]">
          <ul className="divide-y divide-line">
            {v.checks.map((c) => (
              <li key={c.code} className="flex gap-3 py-3 first:pt-0">
                <StatusIcon s={c.status} />
                <div className="min-w-0">
                  <p className="flex flex-wrap items-center gap-2 text-[14.5px] font-medium">
                    {c.label}
                    <Badge tone={statusTone(c.status)}>{STATUS_LABEL[c.status]}</Badge>
                    {c.weight > 0 && <span className="text-[12px] font-normal text-steel">weight {c.weight}</span>}
                  </p>
                  <p className="mt-0.5 text-[14px] text-steel">{c.detail}</p>
                </div>
              </li>
            ))}
          </ul>
          <ScoreChart checks={v.checks} />
        </div>
      </Card>

      {byCheck.length > 0 && (
        <Card>
          <SectionTitle hint="Every finding above links to a stored evidence item. Search results are leads, and a matching website alone does not prove a recruiter is authorised.">Evidence ledger</SectionTitle>
          <div className="space-y-5">
            {byCheck.map(({ c, ev }) => (
              <div key={c.code}>
                <p className="mb-2 text-[13.5px] font-semibold text-steel">{c.label}</p>
                <ul className="space-y-2.5">{ev.map((e) => <EvidenceCard key={e.id} e={e} />)}</ul>
              </div>
            ))}
          </div>
        </Card>
      )}

      <Card>
        <SectionTitle>What to do next</SectionTitle>
        <ul className="list-disc space-y-1.5 pl-5 text-[15px]">{v.recommendations.map((r) => <li key={r}>{r}</li>)}</ul>
        <p className="mt-4 text-[12.5px] text-steel">
          Checked {fmtDate(v.checked_at, true)}. Search: {v.providers_used.search === "not_configured" ? "no provider configured on this server" : v.providers_used.search === "not_used" ? "not needed" : v.providers_used.search}. {v.disclaimer}
        </p>
      </Card>
    </div>
  );
}
