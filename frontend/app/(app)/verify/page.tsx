"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Briefcase, FileUp, Link2, Mail, Scale, Send, Sparkles, Type } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useRef, useState } from "react";
import { MatchPanel } from "@/components/MatchPanel";
import { PageGuide } from "@/components/PageGuide";
import { useToast } from "@/components/Providers";
import { Button, Card, EmptyState, ErrorState, Field, Input, LoadingBlock, Notice, PageHeader, Tabs, Textarea } from "@/components/ui";
import { OpportunityEditor } from "@/components/verification/OpportunityEditor";
import { VerificationReport } from "@/components/verification/Report";
import { ApiError, api, errorText } from "@/lib/api";
import { keys, useOpportunities } from "@/lib/hooks";
import type { Match, Opportunity, Verification } from "@/lib/types";
import { normalizeVerdict, timeAgo, verdictTone } from "@/lib/utils";
import { Badge } from "@/components/ui";

type Mode = "text" | "url" | "upload" | "manual";

// A clearly labelled sample. It is saved with a DEMO DATA flag and is never mixed into live results.
const SCAM_DEMO = "DEMO DATA — URGENT hiring! Work from home data entry, earn Rs 45000 per week, no experience. Selection guaranteed, no interview. Pay Rs 1500 registration fee to UPI ID hrdesk123@ybl today only and share the OTP we send to activate your account.";

// The genuine example is a real, currently published job, because an invented employer can never be verified.
// Jobs close, so the live board is asked for an open one; the fixed link is only used if the board cannot be read.
const REAL_JOB_BOARD = "https://boards-api.greenhouse.io/v1/boards/stripe/jobs";
const realJobLink = (id: number) => `https://boards.greenhouse.io/stripe/jobs/${id}`;
const REAL_JOB_ID = 8185012;

async function findRealJob(): Promise<string> {
  try {
    const res = await fetch(REAL_JOB_BOARD, { signal: AbortSignal.timeout(6000) });
    const { jobs } = (await res.json()) as { jobs: { id: number; title: string; location: { name: string } }[] };
    const open = jobs.find((j) => j.id === REAL_JOB_ID) ?? jobs.find((j) => /software engineer/i.test(j.title) && /bengaluru/i.test(j.location.name)) ?? jobs[0];
    return realJobLink(open?.id ?? REAL_JOB_ID);
  } catch {
    return realJobLink(REAL_JOB_ID);
  }
}

export default function VerifyPage() {
  return (
    <Suspense fallback={<LoadingBlock rows={3} />}>
      <VerifyInner />
    </Suspense>
  );
}

function VerifyInner() {
  const router = useRouter();
  const params = useSearchParams();
  const activeId = params.get("opportunity");
  const qc = useQueryClient();
  const toast = useToast();
  const list = useOpportunities();
  const [mode, setMode] = useState<Mode>("text");
  const [text, setText] = useState("");
  const [url, setUrl] = useState("");
  const [manual, setManual] = useState({ company: "", role: "", location: "", application_url: "", recruiter_email: "", company_domain: "", description: "" });
  const [fallback, setFallback] = useState("");
  const [loadingDemo, setLoadingDemo] = useState(false);
  const file = useRef<HTMLInputElement>(null);

  // Fills in the link tab; the user still presses "Read this page", exactly as with their own link.
  const loadRealJob = async () => {
    setLoadingDemo(true);
    setUrl(await findRealJob());
    setMode("url");
    setLoadingDemo(false);
  };

  const open = (id: string) => router.push(`/verify?opportunity=${id}`);
  const created = (o: Opportunity) => { qc.invalidateQueries({ queryKey: keys.opportunities }); open(o.id); };
  const fail = (e: unknown) => {
    toast.error(errorText(e));
    setFallback(e instanceof ApiError && e.fallback ? e.fallback : "");
  };

  const fromText = useMutation({ mutationFn: () => api.post<Opportunity>("/opportunities", { text }), onSuccess: created, onError: fail });
  const fromUrl = useMutation({ mutationFn: () => api.post<Opportunity>("/opportunities/ingest-url", { url }), onSuccess: created, onError: fail });
  const fromFile = useMutation({ mutationFn: (f: File) => api.upload<Opportunity>("/opportunities/upload", f), onSuccess: created, onError: fail });
  const fromManual = useMutation({ mutationFn: () => api.post<Opportunity>("/opportunities/manual", manual), onSuccess: created, onError: fail });

  return (
    <>
      <PageHeader title="Verify an opportunity" desc="Check a job or internship against official sources before you reply, pay or share anything. Every finding shows its evidence." />
      <PageGuide id="verify" />
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_18rem]">
        <div className="min-w-0 space-y-5">
          <Card>
            <Tabs<Mode>
              value={mode}
              onChange={(m) => { setMode(m); setFallback(""); }}
              tabs={[{ id: "text", label: "Paste text" }, { id: "url", label: "Enter a link" }, { id: "upload", label: "Upload a file" }, { id: "manual", label: "Enter details" }]}
            />
            <div className="mt-5">
              {mode === "text" && (
                <form onSubmit={(e) => { e.preventDefault(); fromText.mutate(); }} className="space-y-3">
                  <Field label="Message or job description" hint="A WhatsApp or email message, or the full ad. You can review what was read before anything is checked.">
                    <Textarea value={text} onChange={(e) => setText(e.target.value)} className="min-h-44" placeholder="Paste the text here…" />
                  </Field>
                  <div className="flex flex-wrap items-center gap-3">
                    <Button type="submit" loading={fromText.isPending} disabled={text.trim().length < 20}><Type className="size-4" aria-hidden /> Read this text</Button>
                    <Button type="button" variant="ghost" size="sm" loading={loadingDemo} onClick={loadRealJob}>Demo: a real job at Stripe</Button>
                    <Button type="button" variant="ghost" size="sm" onClick={() => setText(SCAM_DEMO)}>Demo: a scam-style message</Button>
                  </div>
                </form>
              )}
              {mode === "url" && (
                <form onSubmit={(e) => { e.preventDefault(); fromUrl.mutate(); }} className="space-y-3">
                  <Field label="Link to the job posting" hint="Public pages and Greenhouse or Lever job links work. LinkedIn and Indeed do not allow automated access, so paste their text instead.">
                    <Input type="url" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://" />
                  </Field>
                  <Button type="submit" loading={fromUrl.isPending} disabled={url.trim().length < 8}><Link2 className="size-4" aria-hidden /> Read this page</Button>
                </form>
              )}
              {mode === "upload" && (
                <div className="space-y-3">
                  <p className="text-[14.5px] text-steel">Upload a PDF or Word file of the job notice or offer letter. For a screenshot, type or paste its text under “Paste text” instead.</p>
                  <input ref={file} type="file" accept=".pdf,.docx" className="sr-only" id="opp-file" onChange={(e) => e.target.files?.[0] && fromFile.mutate(e.target.files[0])} />
                  <Button type="button" loading={fromFile.isPending} onClick={() => file.current?.click()}><FileUp className="size-4" aria-hidden /> Choose a file</Button>
                </div>
              )}
              {mode === "manual" && (
                <form onSubmit={(e) => { e.preventDefault(); fromManual.mutate(); }} className="grid gap-3 sm:grid-cols-2">
                  <Field label="Employer"><Input value={manual.company} onChange={(e) => setManual({ ...manual, company: e.target.value })} /></Field>
                  <Field label="Role"><Input value={manual.role} onChange={(e) => setManual({ ...manual, role: e.target.value })} /></Field>
                  <Field label="Location"><Input value={manual.location} onChange={(e) => setManual({ ...manual, location: e.target.value })} /></Field>
                  <Field label="Employer website"><Input value={manual.company_domain} placeholder="example.com" onChange={(e) => setManual({ ...manual, company_domain: e.target.value })} /></Field>
                  <Field label="Application link"><Input type="url" value={manual.application_url} onChange={(e) => setManual({ ...manual, application_url: e.target.value })} /></Field>
                  <Field label="Recruiter email"><Input type="email" value={manual.recruiter_email} onChange={(e) => setManual({ ...manual, recruiter_email: e.target.value })} /></Field>
                  <Field label="Description or message (optional)" className="sm:col-span-2"><Textarea value={manual.description} onChange={(e) => setManual({ ...manual, description: e.target.value })} /></Field>
                  <div className="sm:col-span-2"><Button type="submit" loading={fromManual.isPending} disabled={!manual.company.trim() && !manual.role.trim() && !manual.description.trim()}>Continue</Button></div>
                </form>
              )}
              {fallback && <div className="mt-4"><Notice kind="info" title="Try this instead">{fallback}</Notice></div>}
            </div>
          </Card>

          {activeId ? <Active key={activeId} id={activeId} /> : (
            <EmptyState title="No opportunity open" body="Add one above, or open a recent check from the list." icon={<Scale className="size-5" />} />
          )}
        </div>

        <aside className="xl:sticky xl:top-6 xl:self-start">
          <Card className="p-4">
            <p className="mb-3 text-[14px] font-semibold">Recent opportunities</p>
            {list.isPending ? <LoadingBlock rows={3} /> : list.isError ? <ErrorState message="The list could not be loaded." onRetry={() => list.refetch()} /> : (list.data ?? []).length === 0 ? (
              <p className="text-[13.5px] text-steel">Nothing here yet.</p>
            ) : (
              <ul className="max-h-[28rem] space-y-1 overflow-y-auto">
                {(list.data ?? []).slice(0, 30).map((o) => (
                  <li key={o.id}>
                    <button onClick={() => open(o.id)} className={`w-full rounded-lg px-2.5 py-2 text-left transition-colors hover:bg-neutral-soft ${o.id === activeId ? "bg-accent-soft" : ""}`}>
                      <p className="truncate text-[14px] font-medium">{o.role || "Untitled role"}</p>
                      <p className="truncate text-[12.5px] text-steel">{o.company || "Unknown employer"} · {timeAgo(o.created_at)}</p>
                      {o.is_demo && <Badge tone="blue" className="mt-1 mr-1">DEMO DATA</Badge>}
                      {o.latest ? <Badge tone={verdictTone(o.latest.verdict, o.latest.risk_level)} className="mt-1">{normalizeVerdict(o.latest.verdict)}</Badge> : <Badge className="mt-1">Not verified</Badge>}
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </aside>
      </div>
    </>
  );
}

function Active({ id }: { id: string }) {
  const qc = useQueryClient();
  const toast = useToast();
  const router = useRouter();
  const [editing, setEditing] = useState(false);
  const opp = useQuery({ queryKey: ["opportunity", id], queryFn: () => api.get<Opportunity>(`/opportunities/${id}`) });
  const ver = useQuery({
    queryKey: ["verification", id],
    queryFn: async () => {
      try { return await api.get<Verification>(`/opportunities/${id}/verification`); } catch (e) { if (e instanceof ApiError && e.status === 404) return null; throw e; }
    },
  });
  const [match, setMatch] = useState<Match | null>(null);
  const doMatch = useMutation({ mutationFn: () => api.post<Match>(`/opportunities/${id}/match`), onSuccess: setMatch, onError: (e) => toast.error(errorText(e)) });
  const track = useMutation({
    mutationFn: () => api.post<{ id: string }>("/applications", { opportunity_id: id }),
    onSuccess: () => { toast.success("Added to your tracker."); qc.invalidateQueries({ queryKey: keys.applications }); router.push("/applications"); },
    onError: (e) => {
      if (e instanceof ApiError && e.status === 409) { toast.success("You are already tracking this one."); router.push("/applications"); } else toast.error(errorText(e));
    },
  });
  const del = useMutation({
    mutationFn: () => api.del(`/opportunities/${id}`),
    onSuccess: () => { qc.invalidateQueries({ queryKey: keys.opportunities }); toast.success("Opportunity deleted."); router.push("/verify"); },
    onError: (e) => toast.error(errorText(e)),
  });

  if (opp.isPending || ver.isPending) return <LoadingBlock rows={4} />;
  if (opp.isError || !opp.data) return <ErrorState message={errorText(opp.error)} onRetry={() => opp.refetch()} />;
  const o = opp.data;
  const v = ver.data;

  return (
    <div className="space-y-5">
      <Card className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="flex items-center gap-2 text-[13px] text-steel">{o.is_demo && <Badge tone="blue">DEMO DATA</Badge>}{o.source_type === "search" ? "Found by web search (a lead, not a verified listing)" : o.is_demo ? "Sample for demonstration. Not a real listing." : "Opportunity"}</p>
          <h2 className="text-[20px] font-semibold">{o.role || "Untitled role"}</h2>
          <p className="text-[14.5px] text-steel">{[o.company || "Unknown employer", o.location, o.employment_type !== "unknown" ? o.employment_type : ""].filter(Boolean).join(" · ")}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {v && <Button variant="secondary" size="sm" onClick={() => setEditing((e) => !e)}>{editing ? "Hide details" : "Edit details and re-check"}</Button>}
          <Button variant="secondary" size="sm" onClick={() => doMatch.mutate()} loading={doMatch.isPending}><Scale className="size-4" aria-hidden /> Compare with my profile</Button>
          <Button variant="secondary" size="sm" onClick={() => track.mutate()} loading={track.isPending}><Briefcase className="size-4" aria-hidden /> Track</Button>
          <Link href={`/resume-studio?opportunity=${o.id}`} className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-line-strong bg-surface px-3 text-[13px] font-medium hover:bg-neutral-soft"><Sparkles className="size-4" aria-hidden /> Resume</Link>
          <Link href={`/apply?opportunity=${o.id}`} className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-ink px-3 text-[13px] font-medium text-white hover:bg-[#1b2c45]"><Send className="size-4" aria-hidden /> Apply by email</Link>
          <Link href={`/outreach?opportunity=${o.id}`} className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-line-strong bg-surface px-3 text-[13px] font-medium hover:bg-neutral-soft"><Mail className="size-4" aria-hidden /> Email</Link>
        </div>
      </Card>

      {(!v || editing) && <OpportunityEditor key={o.id + (v?.id ?? "")} opp={o} onVerified={() => { setEditing(false); qc.invalidateQueries({ queryKey: ["opportunity", id] }); }} />}
      {v && <VerificationReport v={v} />}
      {match && <MatchPanel m={match} />}
      <div className="flex justify-end">
        <Button variant="ghost" size="sm" onClick={() => del.mutate()} loading={del.isPending}>Delete this opportunity</Button>
      </div>
    </div>
  );
}
