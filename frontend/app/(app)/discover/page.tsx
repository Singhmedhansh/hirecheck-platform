"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Briefcase, Plus, Search, Trash2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";
import { PageGuide } from "@/components/PageGuide";
import { useToast } from "@/components/Providers";
import { Badge, Button, Card, Checkbox, EmptyState, Field, Input, LoadingBlock, Notice, PageHeader, SectionTitle, Select } from "@/components/ui";
import { ApiError, api, errorText } from "@/lib/api";
import { keys, useProfile } from "@/lib/hooks";
import type { DiscoverResult, Opportunity, Source } from "@/lib/types";
import { csv, normalizeVerdict, pretty, timeAgo, verdictTone } from "@/lib/utils";

const schema = z.object({
  keywords: z.string(),
  skills: z.string(),
  location: z.string().max(120),
  work_mode: z.string(),
  job_type: z.string(),
  experience_level: z.string(),
  use_boards: z.boolean(),
  use_search: z.boolean(),
});
type Values = z.infer<typeof schema>;

export default function DiscoverPage() {
  const profile = useProfile();
  const qc = useQueryClient();
  const toast = useToast();
  const [result, setResult] = useState<DiscoverResult | null>(null);
  const f = useForm<Values>({
    resolver: zodResolver(schema),
    values: {
      keywords: (profile.data?.target_roles ?? []).join(", "),
      skills: (profile.data?.skills ?? []).filter((s) => s.confirmed).slice(0, 6).map((s) => s.name).join(", "),
      location: profile.data?.preferred_locations?.[0] ?? "",
      work_mode: profile.data?.work_modes?.[0] ?? "",
      job_type: profile.data?.job_types?.[0] ?? "",
      experience_level: profile.data?.experience_level ?? "",
      use_boards: true,
      use_search: true,
    },
  });
  const useBoards = useWatch({ control: f.control, name: "use_boards" });
  const useSearchProvider = useWatch({ control: f.control, name: "use_search" });
  const search = useMutation({
    mutationFn: (v: Values) => api.post<DiscoverResult>("/jobs/discover", { keywords: csv(v.keywords), skills: csv(v.skills), location: v.location, work_mode: v.work_mode, job_type: v.job_type, experience_level: v.experience_level, use_boards: v.use_boards, use_search: v.use_search, limit: 25 }),
    onSuccess: (r) => { setResult(r); qc.invalidateQueries({ queryKey: keys.opportunities }); },
    onError: (e) => toast.error(errorText(e)),
  });
  const track = useMutation({
    mutationFn: (id: string) => api.post("/applications", { opportunity_id: id }),
    onSuccess: () => { toast.success("Added to your tracker."); qc.invalidateQueries({ queryKey: keys.applications }); },
    onError: (e) => (e instanceof ApiError && e.status === 409 ? toast.success("Already in your tracker.") : toast.error(errorText(e))),
  });

  return (
    <>
      <PageHeader title="Discover jobs" desc="Search employer job boards and the web. Results are ranked against your confirmed profile. Verify a job before you trust it." />
      <PageGuide id="discover" />
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="min-w-0 space-y-5">
          <Card>
            <form onSubmit={f.handleSubmit((v) => search.mutate(v))} className="grid gap-4 sm:grid-cols-2">
              <Field label="Role keywords (comma separated)"><Input {...f.register("keywords")} placeholder="Backend Intern, Data Analyst" /></Field>
              <Field label="Skills (comma separated)"><Input {...f.register("skills")} placeholder="Python, SQL" /></Field>
              <Field label="Location"><Input {...f.register("location")} placeholder="Bengaluru or Remote" /></Field>
              <Field label="Work mode">
                <Select {...f.register("work_mode")}><option value="">Any</option><option value="remote">Remote</option><option value="hybrid">Hybrid</option><option value="onsite">Onsite</option></Select>
              </Field>
              <Field label="Job type">
                <Select {...f.register("job_type")}><option value="">Any</option>{["internship", "full-time", "part-time", "contract"].map((t) => <option key={t} value={t}>{t}</option>)}</Select>
              </Field>
              <Field label="Experience level">
                <Select {...f.register("experience_level")}><option value="">Any</option><option value="student">Student / intern</option><option value="entry">Entry level</option><option value="mid">Mid level</option></Select>
              </Field>
              <div className="flex flex-wrap gap-x-6 gap-y-2 sm:col-span-2">
                <Checkbox checked={useBoards} onChange={(v) => f.setValue("use_boards", v)} label="Employer job boards I saved" />
                <Checkbox checked={useSearchProvider} onChange={(v) => f.setValue("use_search", v)} label="Search the web" />
              </div>
              <div className="sm:col-span-2"><Button type="submit" loading={search.isPending}><Search className="size-4" aria-hidden /> Search</Button></div>
            </form>
          </Card>

          {search.isPending && <LoadingBlock rows={3} />}
          {result && (
            <>
              <Card>
                <SectionTitle hint="What each source actually returned. Nothing is invented.">Sources</SectionTitle>
                <ul className="space-y-2 text-[14px]">
                  {result.sources.map((s) => (
                    <li key={s.source} className="flex flex-wrap items-center gap-2">
                      <Badge tone={s.status === "ok" ? "good" : s.status === "error" ? "risk" : "neutral"}>{pretty(s.status)}</Badge>
                      <b>{s.source}</b>
                      <span className="text-steel">{s.message}</span>
                    </li>
                  ))}
                </ul>
                {result.notes.map((n) => <div key={n} className="mt-3"><Notice kind="info">{n}</Notice></div>)}
              </Card>
              {result.opportunities.length === 0 ? (
                <EmptyState title="No matching opportunities" body="Add more employers, or try broader role keywords." icon={<Search className="size-5" />} />
              ) : (
                <ul className="space-y-3">
                  {result.opportunities.map((o) => <Result key={o.id} o={o} onTrack={() => track.mutate(o.id)} />)}
                </ul>
              )}
            </>
          )}
          {!result && !search.isPending && <EmptyState title="Run a search to see roles" body="Results are ranked by how well your confirmed profile matches each listing, and show their source and when they were found." icon={<Search className="size-5" />} />}
        </div>
        <Sources />
      </div>
    </>
  );
}

function Result({ o, onTrack }: { o: Opportunity; onTrack: () => void }) {
  return (
    <li className="rounded-xl border border-line bg-surface p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <Link href={`/verify?opportunity=${o.id}`} className="text-[17px] font-semibold hover:underline">{o.role || "Untitled role"}</Link>
          <p className="text-[14.5px] text-steel">{[o.company || "Unknown employer", o.location, o.employment_type !== "unknown" ? o.employment_type : "", o.work_mode !== "unknown" ? o.work_mode : ""].filter(Boolean).join(" · ")}</p>
        </div>
        <div className="text-right">
          <p className="text-[12px] text-steel">Match</p>
          <p className="text-[26px] leading-none font-semibold tabular-nums">{o.match_score === null ? "—" : Math.round(o.match_score)}</p>
        </div>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Badge tone="neutral">Source: {pretty(o.source_type)}</Badge>
        <Badge tone={o.latest ? verdictTone(o.latest.verdict, o.latest.risk_level) : "neutral"}>{o.latest ? normalizeVerdict(o.latest.verdict) : "Not verified yet"}</Badge>
        <span className="text-[12.5px] text-steel">Found {timeAgo(o.created_at)}</span>
      </div>
      {o.warnings.length > 0 && <p className="mt-2 text-[13px] text-warn">{o.warnings[0]}</p>}
      <div className="mt-4 flex flex-wrap gap-2">
        <Link href={`/verify?opportunity=${o.id}`} className="inline-flex h-8 items-center rounded-lg bg-ink px-3 text-[13px] font-medium text-white hover:bg-[#1b2c45]">{o.latest ? "Open report" : "Verify"}</Link>
        <Button variant="secondary" size="sm" onClick={onTrack}><Briefcase className="size-4" aria-hidden /> Track</Button>
      </div>
    </li>
  );
}

function Sources() {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["sources"], queryFn: () => api.get<Source[]>("/discovery/sources") });
  const [kind, setKind] = useState<"greenhouse" | "lever">("greenhouse");
  const [token, setToken] = useState("");
  const [label, setLabel] = useState("");
  const add = useMutation({
    mutationFn: () => api.post("/discovery/sources", { kind, token: token.trim(), label: label.trim() }),
    onSuccess: () => { setToken(""); setLabel(""); qc.invalidateQueries({ queryKey: ["sources"] }); toast.success("Board saved."); },
    onError: (e) => toast.error(errorText(e)),
  });
  const starters = useQuery({ queryKey: ["starters"], queryFn: () => api.get<{ kind: string; token: string; label: string }[]>("/discovery/starters"), staleTime: Infinity });
  const addOne = useMutation({
    mutationFn: (s: { kind: string; token: string; label: string }) => api.post("/discovery/sources", s),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["sources"] }); toast.success("Employer added."); },
    onError: (e) => toast.error(errorText(e)),
  });
  const suggested = (starters.data ?? []).filter((s) => !(q.data ?? []).some((x) => x.token === s.token));
  const del = useMutation({ mutationFn: (id: string) => api.del(`/discovery/sources/${id}`), onSuccess: () => qc.invalidateQueries({ queryKey: ["sources"] }) });

  return (
    <aside className="xl:sticky xl:top-6 xl:self-start">
      <Card className="p-4">
        <p className="text-[15px] font-semibold">Employer job boards</p>
        <p className="mt-1 text-[13px] text-steel">Add a company’s public Greenhouse board token (boards.greenhouse.io/<b>token</b>) or Lever site name (jobs.lever.co/<b>name</b>).</p>
        {q.isPending ? <div className="mt-3"><LoadingBlock rows={1} /></div> : (
          <ul className="mt-3 space-y-1.5">
            {(q.data ?? []).map((s) => (
              <li key={s.id} className="flex items-center justify-between gap-2 rounded-lg bg-neutral-soft px-2.5 py-1.5 text-[13.5px]">
                <span className="min-w-0 truncate"><b>{s.label || s.token}</b> <span className="text-steel">{s.kind}:{s.token}</span></span>
                <button aria-label={`Remove ${s.token}`} onClick={() => del.mutate(s.id)} className="text-steel hover:text-risk"><Trash2 className="size-4" /></button>
              </li>
            ))}
            {(q.data ?? []).length === 0 && <li className="text-[13px] text-steel">No boards saved yet.</li>}
          </ul>
        )}
        {suggested.length > 0 && (
          <div className="mt-4">
            <p className="text-[13px] font-medium">Suggested employers</p>
            <div className="mt-1.5 flex flex-wrap gap-1.5">
              {suggested.map((s) => <button key={s.token} type="button" disabled={addOne.isPending} onClick={() => addOne.mutate(s)} aria-label={`Add ${s.label}`} className="inline-flex min-h-8 items-center gap-1 rounded-lg border border-line-strong bg-surface px-2.5 text-[13px] hover:border-accent hover:text-accent-ink disabled:opacity-60"><Plus className="size-3.5" aria-hidden />{s.label}</button>)}
            </div>
          </div>
        )}
        <form className="mt-4 space-y-2.5" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
          <Select aria-label="Board type" value={kind} onChange={(e) => setKind(e.target.value as "greenhouse" | "lever")}><option value="greenhouse">Greenhouse</option><option value="lever">Lever</option></Select>
          <Input aria-label="Board token" placeholder="Board token or site name" value={token} onChange={(e) => setToken(e.target.value)} />
          <Input aria-label="Employer name" placeholder="Employer name (recommended)" value={label} onChange={(e) => setLabel(e.target.value)} />
          <Button type="submit" size="sm" loading={add.isPending} disabled={token.trim().length < 2}><Plus className="size-4" aria-hidden /> Save board</Button>
        </form>
      </Card>
    </aside>
  );
}
