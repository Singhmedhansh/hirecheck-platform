"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, CircleDashed, Loader2, Play, Sparkles, Square, XCircle } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { AiToggle } from "@/components/AiToggle";
import { PageGuide } from "@/components/PageGuide";
import { useToast } from "@/components/Providers";
import { Badge, Button, Card, Checkbox, EmptyState, ErrorState, Field, Input, ListInput, LoadingBlock, Meter, Notice, PageHeader, SectionTitle, Textarea } from "@/components/ui";
import { api, errorText } from "@/lib/api";
import type { AgentDecision, AgentItem, AgentRun, AgentSettings, Settings } from "@/lib/types";
import { fmtDate, pretty, statusTone, timeAgo } from "@/lib/utils";

const ACTIVE = ["PENDING", "RUNNING"];
const EXAMPLES = ["Find software engineer internships in Bengaluru", "Find data analyst roles for a fresher in India", "Look for backend roles at Stripe, Groww or Razorpay"];

export default function AgentPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const settings = useQuery({ queryKey: ["settings"], queryFn: () => api.get<Settings>("/settings") });
  const runs = useQuery({
    queryKey: ["agent-runs"],
    queryFn: () => api.get<AgentRun[]>("/agent/runs"),
    refetchInterval: (q) => ((q.state.data ?? []).some((r) => ACTIVE.includes(r.status)) ? 2500 : false),
  });
  const latest = (runs.data ?? [])[0];
  const active = latest && ACTIVE.includes(latest.status) ? latest : undefined;

  const [goal, setGoal] = useState("");
  const [useAi, setUseAi] = useState(false);
  const start = useMutation({
    mutationFn: (body: { goal?: string; use_ai?: boolean }) => api.post<AgentRun>("/agent/runs", body),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["agent-runs"] }); toast.success("Agent run started."); },
    onError: (e) => toast.error(errorText(e)),
  });
  const cancel = useMutation({
    mutationFn: (id: string) => api.post(`/agent/runs/${id}/cancel`),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["agent-runs"] }); toast.success("Cancelling. No new external actions will start."); },
    onError: (e) => toast.error(errorText(e)),
  });

  return (
    <>
      <PageHeader title="AI agent" desc="Give the agent a goal. It plans the search, checks each job for fraud, matches it to your profile, tailors your resume and writes the application. Every send waits for your approval." />
      <PageGuide id="agent" />
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="min-w-0 space-y-5">
          <Card>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-[18px] font-semibold">What should the agent do?</h2>
              {active && <Button variant="secondary" onClick={() => cancel.mutate(active.id)} loading={cancel.isPending}><Square className="size-4" aria-hidden /> Cancel run</Button>}
            </div>
            {!active && (
              <form className="mt-3 space-y-4" onSubmit={(e) => { e.preventDefault(); start.mutate({ goal: goal.trim(), use_ai: useAi }); }}>
                <Field label="Your goal" hint="Say the role, place and any employers you like. The AI reads this text to plan the search.">
                  <Textarea value={goal} onChange={(e) => setGoal(e.target.value)} maxLength={400} className="min-h-20" placeholder={EXAMPLES[0]} />
                </Field>
                <div className="flex flex-wrap gap-2">{EXAMPLES.map((x) => <Button key={x} type="button" size="sm" variant="secondary" className="h-auto py-1.5 text-left whitespace-normal" onClick={() => setGoal(x)}>{x}</Button>)}</div>
                <AiToggle checked={useAi} onChange={setUseAi} what="Tailor resumes and write emails with AI" />
                <div className="flex flex-wrap gap-2">
                  <Button type="submit" loading={start.isPending} disabled={goal.trim().length < 5}><Sparkles className="size-4" aria-hidden /> Start the agent</Button>
                  <Button type="button" variant="ghost" onClick={() => start.mutate({})} disabled={start.isPending}><Play className="size-4" aria-hidden /> Start agent run with my saved settings</Button>
                </div>
              </form>
            )}
          </Card>

          {runs.isPending ? <LoadingBlock rows={3} /> : runs.isError ? <ErrorState message={errorText(runs.error)} onRetry={() => runs.refetch()} /> : !latest ? (
            <EmptyState title="No runs yet" body="Type a goal and start. Every decision and step appears here as it happens." icon={<CircleDashed className="size-5" />} />
          ) : <RunView key={latest.id} id={latest.id} />}

          {(runs.data ?? []).length > 1 && (
            <Card>
              <SectionTitle>Earlier runs</SectionTitle>
              <ul className="divide-y divide-line text-[14px]">
                {(runs.data ?? []).slice(1).map((r) => (
                  <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5 first:pt-0 last:pb-0">
                    <span>{fmtDate(r.created_at, true)}</span>
                    <span className="flex items-center gap-2"><span className="text-steel">{String(r.summary?.prepared ?? 0)} prepared</span><Badge tone={statusTone(r.status)}>{pretty(r.status)}</Badge></span>
                  </li>
                ))}
              </ul>
            </Card>
          )}
        </div>
        <SettingsCard s={settings.data} loading={settings.isPending} />
      </div>
    </>
  );
}

function RunView({ id }: { id: string }) {
  const q = useQuery({
    queryKey: ["agent-run", id],
    queryFn: () => api.get<AgentRun>(`/agent/runs/${id}`),
    refetchInterval: (query) => (query.state.data && ACTIVE.includes(query.state.data.status) ? 2000 : false),
  });
  if (q.isPending) return <LoadingBlock rows={3} />;
  if (q.isError || !q.data) return <ErrorState message={errorText(q.error)} onRetry={() => q.refetch()} />;
  const r = q.data;
  const s = r.summary as Record<string, number | string | undefined>;
  const running = ACTIVE.includes(r.status);
  const tone = statusTone(r.status);

  return (
    <Card>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          {running ? <Loader2 className="size-5 animate-spin text-blue" aria-hidden /> : r.status === "FAILED" ? <XCircle className="size-5 text-risk" aria-hidden /> : <CheckCircle2 className="size-5 text-good" aria-hidden />}
          <h2 className="text-[18px] font-semibold">{r.stage || pretty(r.status)}</h2>
        </div>
        <Badge tone={tone}>{pretty(r.status)}</Badge>
      </div>
      <div className="mt-3"><Meter value={r.progress} tone={r.status === "FAILED" ? "risk" : "blue"} label="Run progress" /></div>
      <p className="mt-1 text-[12.5px] text-steel">Started {timeAgo(r.started_at ?? r.created_at)}. You can leave this page; the run continues and its progress is saved.</p>
      {r.error && <div className="mt-3"><Notice kind={r.status === "NEEDS_USER_INPUT" ? "warn" : "error"}>{r.error}</Notice></div>}
      {typeof s?.message === "string" && <div className="mt-3"><Notice kind="info">{s.message}</Notice></div>}

      {!running && (
        <dl className="mt-4 grid grid-cols-2 gap-3 text-[14px] sm:grid-cols-4">
          {[["Considered", s.considered], ["Prepared", s.prepared], ["Held for risk", s.excluded_risk], ["Below your match", s.excluded_low_match], ["Needs your input", s.needs_input], ["Awaiting approval", s.queued], ["Errors", s.failed]].filter(([, v]) => v !== undefined).map(([k, v]) => (
            <div key={String(k)} className="rounded-lg bg-neutral-soft px-3 py-2"><dt className="text-[12px] text-steel">{String(k)}</dt><dd className="text-[20px] font-semibold tabular-nums">{String(v)}</dd></div>
          ))}
        </dl>
      )}
      {r.status === "AWAITING_APPROVAL" && <div className="mt-4"><Link href="/approvals" className="inline-flex h-10 items-center rounded-lg bg-ink px-4 text-sm font-medium text-white hover:bg-[#1b2c45]">Review what was prepared</Link></div>}

      {typeof r.settings?.goal === "string" && r.settings.goal && <p className="mt-4 text-[14.5px]"><b>Goal:</b> {r.settings.goal}</p>}
      {Array.isArray(s?.decisions) && (
        <div className="mt-4">
          <p className="mb-2 text-[14px] font-semibold">What the agent decided</p>
          <ol className="space-y-2">
            {(s.decisions as unknown as AgentDecision[]).map((d) => (
              <li key={d.at} className="rounded-lg border border-line p-3 text-[14px]">
                <p className="flex flex-wrap items-center gap-2 font-medium">{d.title} <Badge tone={d.by.startsWith("ai:") ? "blue" : "neutral"}>{d.by.startsWith("ai:") ? "Decided by AI" : "Built-in rule"}</Badge></p>
                <p className="mt-1 text-steel">{d.text}</p>
              </li>
            ))}
          </ol>
        </div>
      )}

      {(r.items ?? []).length > 0 && (
        <div className="mt-6">
          <p className="mb-2 text-[14px] font-semibold">Per opportunity</p>
          <ul className="space-y-2">{(r.items ?? []).map((i) => <ItemRow key={i.id} item={i} />)}</ul>
        </div>
      )}
      {Array.isArray(s?.sources) && (s.sources as unknown as { source: string; status: string; message: string }[]).length > 0 && (
        <details className="mt-5 text-[13.5px]"><summary className="cursor-pointer font-medium">Sources read</summary>
          <ul className="mt-2 space-y-1 text-steel">{(s.sources as unknown as { source: string; status: string; message: string }[]).map((x, n) => <li key={n}><b className="text-ink">{x.source}</b>: {x.message}</li>)}</ul>
        </details>
      )}
    </Card>
  );
}

const OUTCOME: Record<string, { label: string; tone: "good" | "warn" | "risk" | "neutral" | "blue" }> = {
  discovered: { label: "Discovered", tone: "neutral" }, awaiting_approval: { label: "Awaiting your approval", tone: "warn" }, prepared: { label: "Prepared", tone: "blue" },
  excluded_risk: { label: "Held back for risk or thin evidence", tone: "risk" }, excluded_low_match: { label: "Below your match threshold", tone: "neutral" }, failed: { label: "Error", tone: "risk" },
};

function ItemRow({ item }: { item: AgentItem }) {
  const o = OUTCOME[item.outcome] ?? { label: pretty(item.outcome), tone: "neutral" as const };
  return (
    <li className="rounded-lg border border-line p-3.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-[14.5px] font-medium">{item.title}</p>
        <Badge tone={o.tone}>{o.label}</Badge>
      </div>
      <ol className="mt-2 space-y-1 text-[13px]">
        {item.steps.map((s, i) => (
          <li key={i} className="flex gap-2"><span className="w-20 shrink-0 font-medium capitalize">{s.step}</span><span className="text-steel">{s.detail || pretty(s.status)}</span></li>
        ))}
      </ol>
      {item.error && <p className="mt-1 text-[13px] text-risk">{item.error}</p>}
      {item.opportunity_id && <Link href={`/verify?opportunity=${item.opportunity_id}`} className="mt-2 inline-block text-[13px] text-blue underline underline-offset-2">Open the verification report</Link>}
    </li>
  );
}

function SettingsCard({ s, loading }: { s?: Settings; loading: boolean }) {
  if (loading || !s) return <LoadingBlock rows={4} />;
  return <SettingsForm key={JSON.stringify(s.agent)} s={s} />;
}

function SettingsForm({ s }: { s: Settings }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [a, setA] = useState<AgentSettings>(s.agent);
  const save = useMutation({
    mutationFn: () => api.put("/settings", { agent: a }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["settings"] }); toast.success("Agent settings saved."); },
    onError: (e) => toast.error(errorText(e)),
  });
  const num = (k: keyof AgentSettings, label: string, hint?: string) => (
    <Field label={label} hint={hint}><Input type="number" min={0} max={100} value={a[k] as number} onChange={(e) => setA({ ...a, [k]: Number(e.target.value) })} /></Field>
  );
  return (
    <aside className="xl:sticky xl:top-6 xl:self-start">
      <Card className="p-5">
        <p className="text-[16px] font-semibold">Agent settings</p>
        <div className="mt-4 space-y-4">
          <Field label="Roles (comma separated)" hint="Leave empty to use the roles in your profile."><ListInput value={a.roles} onChange={(roles) => setA({ ...a, roles })} placeholder="Backend Intern" /></Field>
          <Field label="Locations (comma separated)"><ListInput value={a.locations} onChange={(locations) => setA({ ...a, locations })} placeholder="Bengaluru" /></Field>
          {num("min_match", "Minimum match score", "Roles below this are skipped.")}
          {num("min_credibility", "Minimum credibility score")}
          {num("min_coverage", "Minimum evidence coverage (%)", "Share of checks that must have been completed.")}
          <Field label="Most opportunities per run" hint={`Up to ${s.max_opportunities_ceiling * 2}.`}><Input type="number" min={1} max={25} value={a.max_opportunities} onChange={(e) => setA({ ...a, max_opportunities: Number(e.target.value) })} /></Field>
          <div className="space-y-2.5">
            <Checkbox checked={a.prepare_only} onChange={(prepare_only) => setA({ ...a, prepare_only })} label={<span><b>Prepare only</b><span className="block text-[13px] text-steel">Build packs but do not propose any emails or submissions. Turn off to queue them for your approval.</span></span>} />
            <Checkbox checked={a.include_saved_sources} onChange={(include_saved_sources) => setA({ ...a, include_saved_sources })} label="Read my saved employer boards" />
            <Checkbox checked={a.use_search} onChange={(use_search) => setA({ ...a, use_search })} label="Use web search if configured" />
          </div>
          <Notice kind="info" title="Always on">Approval before every email and every application is enforced by the server. It cannot be switched off here.</Notice>
          <Button onClick={() => save.mutate()} loading={save.isPending} className="w-full">Save settings</Button>
        </div>
      </Card>
    </aside>
  );
}
