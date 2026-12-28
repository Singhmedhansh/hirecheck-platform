"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Paperclip, Send, Sparkles } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { AiToggle } from "@/components/AiToggle";
import { PageGuide } from "@/components/PageGuide";
import { useToast } from "@/components/Providers";
import { Badge, Button, Card, Checkbox, EmptyState, Field, Input, LoadingBlock, Notice, PageHeader, SectionTitle, Select, Textarea } from "@/components/ui";
import { ApiError, api, errorText } from "@/lib/api";
import { keys, useOpportunities } from "@/lib/hooks";
import type { Draft, PreparedApplication, ResumeContent } from "@/lib/types";
import { normalizeVerdict, verdictTone } from "@/lib/utils";

export default function ApplyPage() {
  return (
    <Suspense fallback={<LoadingBlock rows={3} />}>
      <Apply />
    </Suspense>
  );
}

function Apply() {
  const router = useRouter();
  const oppId = useSearchParams().get("opportunity") ?? "";
  const opps = useOpportunities();
  const toast = useToast();
  const [useAi, setUseAi] = useState(false);
  const [prepared, setPrepared] = useState<PreparedApplication | null>(null);
  const opp = (opps.data ?? []).find((o) => o.id === oppId);
  const prepare = useMutation({
    mutationFn: () => api.post<PreparedApplication>("/outreach/applications/prepare", { opportunity_id: oppId, use_ai: useAi }),
    onSuccess: setPrepared,
    onError: (e) => toast.error(errorText(e)),
  });

  return (
    <>
      <PageHeader title="Apply by email" desc="HireCheck finds the employer’s published hiring address, tailors your resume and writes the email. You read it, then approve that one send." />
      <PageGuide id="apply" />
      <div className="max-w-4xl space-y-6">
        <Card>
          <SectionTitle hint="Check a job first, so you know who you are writing to.">1. Choose the job</SectionTitle>
          <div className="flex flex-wrap items-end gap-3">
            <Field label="Job" className="min-w-64 flex-1">
              <Select value={oppId} onChange={(e) => { setPrepared(null); router.push(e.target.value ? `/apply?opportunity=${e.target.value}` : "/apply"); }}>
                <option value="">Choose a job you have added</option>
                {(opps.data ?? []).map((o) => <option key={o.id} value={o.id}>{o.role || "Untitled"} — {o.company || "Unknown employer"}</option>)}
              </Select>
            </Field>
            <Button onClick={() => prepare.mutate()} loading={prepare.isPending} disabled={!oppId}><Sparkles className="size-4" aria-hidden /> {prepared ? "Prepare again" : "Prepare my application"}</Button>
          </div>
          <div className="mt-4"><AiToggle checked={useAi} onChange={setUseAi} what="Write the email and tailor the resume with AI" /></div>
          {opp && (
            <p className="mt-3 flex flex-wrap items-center gap-2 text-[14px] text-steel">
              {opp.latest ? <>Verification: <Badge tone={verdictTone(opp.latest.verdict, opp.latest.risk_level)}>{normalizeVerdict(opp.latest.verdict)}</Badge></> : <>This job has not been verified. <Link className="text-blue underline" href={`/verify?opportunity=${opp.id}`}>Verify it first</Link></>}
            </p>
          )}
          {prepare.isPending && <p className="mt-3 text-[14px] text-steel" role="status">Looking for the employer’s hiring address and tailoring your resume. This can take a few seconds.</p>}
        </Card>
        {prepared ? <Review key={prepared.draft.id} p={prepared} /> : !prepare.isPending && <EmptyState title="Nothing prepared yet" body="Choose a job, then prepare your application. Nothing is sent at this step." icon={<Send className="size-5" />} />}
      </div>
    </>
  );
}

function Review({ p }: { p: PreparedApplication }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [to, setTo] = useState(p.draft.recipient);
  const [source, setSource] = useState(p.draft.recipient_source);
  const [subject, setSubject] = useState(p.draft.subject);
  const [body, setBody] = useState(p.draft.body);
  const [accurate, setAccurate] = useState(false);
  const [risk, setRisk] = useState(false);
  const [needsRisk, setNeedsRisk] = useState(false);
  const [result, setResult] = useState<Draft | null>(null);

  const send = useMutation({
    mutationFn: async () => {
      // Save exactly what is on screen first, so the approved text is the text that goes out.
      await api.put<Draft>(`/outreach/drafts/${p.draft.id}`, { recipient: to.trim(), recipient_source: source.trim(), subject, body });
      return api.post<Draft>(`/outreach/drafts/${p.draft.id}/send-application`, { confirmed_accurate: accurate, acknowledge_risk: risk });
    },
    onSuccess: (d) => {
      setResult(d);
      qc.invalidateQueries({ queryKey: ["drafts"] });
      qc.invalidateQueries({ queryKey: keys.applications });
      if (d.status === "SENT") toast.success("Application sent."); else toast.error(d.error || "The application was not sent.");
    },
    onError: (e) => { if (e instanceof ApiError && /risk/i.test(e.message)) setNeedsRisk(true); toast.error(errorText(e)); },
  });

  if (result?.status === "SENT") {
    return (
      <Card>
        <p className="flex items-center gap-2 text-[19px] font-semibold"><CheckCircle2 className="size-5 text-good" aria-hidden /> Application sent</p>
        <p className="mt-2 text-[15px]">Your email and resume went to <b className="break-all">{result.recipient}</b>. Replies come straight to your own inbox.</p>
        <Link href="/applications" className="mt-4 inline-flex h-10 items-center rounded-lg bg-ink px-4 text-sm font-medium text-white">Open the tracker</Link>
      </Card>
    );
  }
  const unknown = result?.status === "SEND_STATUS_UNKNOWN";

  return (
    <>
      <Card>
        <SectionTitle hint="HireCheck fills in only an address the employer has published, and never guesses one. Check anything marked “Not confirmed” yourself.">2. Who it goes to</SectionTitle>
        {p.contacts.length > 0 ? (
          <ul className="mb-4 space-y-2">
            {p.contacts.map((c) => (
              <li key={c.email} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-line p-3">
                <div className="min-w-0">
                  <p className="font-medium break-all">{c.email} <Badge tone={c.kind === "unconfirmed" ? "warn" : c.kind === "general" ? "neutral" : "good"}>{{ listing: "From the listing", hiring: "Hiring address", general: "General address", unconfirmed: "Not confirmed" }[c.kind]}</Badge></p>
                  <p className="text-[13px] break-words text-steel">{c.source}</p>
                </div>
                {to !== c.email && <Button size="sm" variant="secondary" onClick={() => { setTo(c.email); setSource(c.source); }}>Use this</Button>}
              </li>
            ))}
          </ul>
        ) : (
          <div className="mb-4"><Notice kind="warn" title="No published hiring address was found">Many employers only accept applications on their own site. Apply there, or enter an address the employer gave you and say where it came from.</Notice></div>
        )}
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="To"><Input type="email" value={to} onChange={(e) => { setTo(e.target.value); setSource(""); }} placeholder="careers@company.com" /></Field>
          <Field label="Where this address came from" hint="Required before sending."><Input value={source} onChange={(e) => setSource(e.target.value)} /></Field>
        </div>
      </Card>

      <Card>
        <SectionTitle hint={p.draft.generated_by.startsWith("ai:") ? "Written by AI for this job and checked against your profile. Read it and edit anything." : "Written from your confirmed profile. Edit anything."}>3. Your email</SectionTitle>
        {p.skills.length > 0 && <p className="mb-3 flex flex-wrap items-center gap-1.5 text-[13.5px] text-steel">Skills highlighted: {p.skills.map((s) => <Badge key={s} tone="good">{s}</Badge>)}</p>}
        {(p.warnings ?? []).length > 0 && <div className="mb-3"><Notice kind="warn">{p.warnings!.join(" ")}</Notice></div>}
        <div className="grid gap-4">
          <Field label="Subject"><Input value={subject} onChange={(e) => setSubject(e.target.value)} /></Field>
          <Field label="Message"><Textarea value={body} onChange={(e) => setBody(e.target.value)} className="min-h-80" /></Field>
        </div>
      </Card>

      <Card>
        <SectionTitle hint="Attached as a PDF.">4. Your resume</SectionTitle>
        {p.resume.warnings.length > 0 && <div className="mb-3"><Notice kind="warn" title="Read before sending"><ul className="list-disc pl-5">{p.resume.warnings.map((w) => <li key={w}>{w}</li>)}</ul></Notice></div>}
        {p.resume.content && <ResumePreview c={p.resume.content} />}
        <p className="mt-3 text-[13.5px] text-steel">Want to change it? <Link className="text-blue underline" href="/profile">Edit your profile</Link>, then prepare again.</p>
      </Card>

      <Card>
        <SectionTitle>5. Approve and send</SectionTitle>
        <p className="flex flex-wrap items-center gap-1.5 text-[14.5px]"><Paperclip className="size-4" aria-hidden /> One email with your resume to <b className="break-all">{to || "(no address yet)"}</b>. It cannot be undone once sent.</p>
        {p.sender === "resend" && <p className="mt-1 text-[13.5px] text-steel">Sent as you, via HireCheck{p.sender_address ? ` (${p.sender_address})` : ""}. Replies go to your own email address.</p>}
        {!p.sender && <div className="mt-3"><Notice kind="info">No sending account is connected. <Link className="underline" href="/settings">Connect one in Settings</Link>, then prepare again.</Notice></div>}
        {result && <div className="mt-3"><Notice kind="warn" title={unknown ? "Send status unknown" : "Not sent"}>{result.error}</Notice></div>}
        <div className="mt-4 space-y-3">
          <Checkbox checked={accurate} onChange={setAccurate} label="I have read the email and resume, and everything in them is true." />
          {needsRisk && <Checkbox checked={risk} onChange={setRisk} label="This job has serious risk signals. I understand and still want to contact this sender." />}
          <Button onClick={() => send.mutate()} loading={send.isPending} disabled={!accurate || !to.trim() || !source.trim() || !p.sender || unknown || (needsRisk && !risk)}><Send className="size-4" aria-hidden /> Approve and send application</Button>
        </div>
      </Card>
    </>
  );
}

function ResumePreview({ c }: { c: ResumeContent }) {
  const head = "mt-4 mb-1 border-b border-line pb-1 text-[12px] font-semibold text-steel uppercase";
  return (
    <div className="rounded-lg border border-line bg-white p-5 text-[14px]">
      <p className="text-[20px] font-semibold">{c.header.name}</p>
      <p className="text-[13px] break-words text-steel">{[c.header.email, c.header.phone, c.header.location, ...c.header.links].filter(Boolean).join("  ·  ")}</p>
      {c.summary && <p className="mt-3">{c.summary}</p>}
      {c.skills.length > 0 && <><p className={head}>Skills</p>{c.skills.map((g) => <p key={g.category}><b>{g.category}:</b> {g.items.join(", ")}</p>)}</>}
      {c.experience.length > 0 && <><p className={head}>Experience</p>{c.experience.map((e) => <div key={e.id} className="mb-2"><p className="font-medium">{[e.role, e.organisation].filter(Boolean).join(", ")} <span className="font-normal text-steel">{e.dates}</span></p><ul className="list-disc pl-5">{e.bullets.map((b, i) => <li key={i}>{b.text}</li>)}</ul></div>)}</>}
      {c.projects.length > 0 && <><p className={head}>Projects</p>{c.projects.map((e) => <div key={e.id} className="mb-2"><p className="font-medium">{e.name} <span className="font-normal text-steel">{e.technologies.join(", ")}</span></p><ul className="list-disc pl-5">{e.bullets.map((b, i) => <li key={i}>{b.text}</li>)}</ul></div>)}</>}
      {c.education.length > 0 && <><p className={head}>Education</p>{c.education.map((e) => <p key={e.id}><b>{[e.degree, e.field_of_study].filter(Boolean).join(", ")}</b> {e.institution} <span className="text-steel">{e.years}</span></p>)}</>}
      {c.achievements.length > 0 && <><p className={head}>Achievements</p><ul className="list-disc pl-5">{c.achievements.map((a) => <li key={a.id}>{[a.title, a.issuer, a.year].filter(Boolean).join(", ")}</li>)}</ul></>}
    </div>
  );
}
