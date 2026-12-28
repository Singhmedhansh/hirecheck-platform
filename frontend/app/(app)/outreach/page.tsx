"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Mail, Paperclip, Send } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { EmailConnect } from "@/components/EmailConnect";
import { PageGuide } from "@/components/PageGuide";
import { AiToggle } from "@/components/AiToggle";
import { useToast } from "@/components/Providers";
import { Badge, Button, Card, Checkbox, EmptyState, ErrorState, Field, Input, LoadingBlock, Notice, PageHeader, SectionTitle, Select, Textarea } from "@/components/ui";
import { ApiError, api, errorText } from "@/lib/api";
import { useOpportunities } from "@/lib/hooks";
import type { Draft, DraftList, Letter, Resume } from "@/lib/types";
import { fmtDate, pretty, statusTone } from "@/lib/utils";

export default function OutreachPage() {
  return (
    <Suspense fallback={<LoadingBlock rows={3} />}>
      <Outreach />
    </Suspense>
  );
}

function Outreach() {
  const router = useRouter();
  const params = useSearchParams();
  const oppId = params.get("opportunity") ?? "";
  const did = params.get("draft") ?? "";
  const opps = useOpportunities();
  const qc = useQueryClient();
  const toast = useToast();
  const [recipient, setRecipient] = useState("");
  const [source, setSource] = useState("");
  const [tone, setTone] = useState("professional");
  const [useAi, setUseAi] = useState(false);
  const [att, setAtt] = useState<Record<string, boolean>>({});
  const go = (o: string, d = "") => router.push(`/outreach?${new URLSearchParams({ ...(o ? { opportunity: o } : {}), ...(d ? { draft: d } : {}) }).toString()}`);

  const opp = (opps.data ?? []).find((o) => o.id === oppId);
  const resumes = useQuery({ queryKey: ["resumes", oppId], queryFn: () => api.get<Resume[]>(`/resumes?opportunity_id=${oppId}`), enabled: !!oppId });
  const letters = useQuery({ queryKey: ["letters", oppId], queryFn: () => api.get<Letter[]>(`/cover-letters?opportunity_id=${oppId}`), enabled: !!oppId });
  const drafts = useQuery({ queryKey: ["drafts"], queryFn: () => api.get<DraftList>("/outreach/drafts") });
  const exportedResumes = (resumes.data ?? []).filter((r) => r.has_pdf || r.has_docx);
  const exportedLetters = (letters.data ?? []).filter((l) => l.has_pdf || l.has_docx);

  const create = useMutation({
    mutationFn: () => {
      const attachments = [...exportedResumes.filter((r) => att[r.id]).map((r) => ({ type: "resume", id: r.id })), ...exportedLetters.filter((l) => att[l.id]).map((l) => ({ type: "cover_letter", id: l.id }))];
      return api.post<Draft>("/outreach/draft", { opportunity_id: oppId || null, recipient: recipient.trim(), recipient_source: source.trim(), tone, use_ai: useAi, attachments });
    },
    onSuccess: (d) => { qc.invalidateQueries({ queryKey: ["drafts"] }); d.warnings?.forEach((w) => toast.error(w)); toast.success("Draft ready. Nothing has been sent."); go(oppId, d.id); },
    onError: (e) => toast.error(errorText(e)),
  });

  return (
    <>
      <PageHeader title="Recruiter outreach" desc="Write a short, personal email from your confirmed profile. Nothing is ever sent until you press Approve and send, one recipient at a time." />
      <PageGuide id="outreach" />
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="min-w-0 space-y-6">
          <Card>
            <SectionTitle hint="HireCheck never guesses an address or scrapes contacts. Use an address from the listing, the company’s careers page, or someone who gave you permission.">New email</SectionTitle>
            <form className="grid gap-4 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); create.mutate(); }}>
              <Field label="Opportunity" className="sm:col-span-2">
                <Select value={oppId} onChange={(e) => go(e.target.value)}>
                  <option value="">No specific opportunity</option>
                  {(opps.data ?? []).map((o) => <option key={o.id} value={o.id}>{o.role || "Untitled"} — {o.company || "Unknown employer"}</option>)}
                </Select>
              </Field>
              <Field label="Recipient email"><Input type="email" value={recipient} onChange={(e) => setRecipient(e.target.value)} placeholder={opp?.recruiter_email || "name@company.com"} /></Field>
              <Field label="Where this address came from" hint="Required before sending."><Input value={source} onChange={(e) => setSource(e.target.value)} placeholder="e.g. the careers page, or the recruiter’s message" /></Field>
              {opp?.recruiter_email && !recipient && <div className="sm:col-span-2"><Button type="button" variant="secondary" size="sm" className="h-auto max-w-full py-2 text-left break-all whitespace-normal" onClick={() => { setRecipient(opp.recruiter_email); setSource("Recruiter address stated in the job listing"); }}>Use the address from the listing ({opp.recruiter_email})</Button></div>}
              <Field label="Tone"><Select value={tone} onChange={(e) => setTone(e.target.value)}><option value="professional">Professional</option><option value="concise">Concise</option><option value="warm">Warm</option></Select></Field>
              <div className="flex items-end"><AiToggle checked={useAi} onChange={setUseAi} what="Write it with AI" /></div>
              {oppId && (
                <div className="sm:col-span-2">
                  <p className="mb-1.5 flex items-center gap-1.5 text-[13.5px] font-medium"><Paperclip className="size-4" aria-hidden /> Attachments</p>
                  {exportedResumes.length + exportedLetters.length === 0 ? (
                    <p className="text-[13.5px] text-steel">No exported documents for this role yet. <Link className="text-blue underline" href={`/resume-studio?opportunity=${oppId}`}>Review and export a resume in Resume builder</Link>.</p>
                  ) : (
                    <div className="space-y-1.5">
                      {exportedResumes.map((r) => <Checkbox key={r.id} checked={!!att[r.id]} onChange={(v) => setAtt({ ...att, [r.id]: v })} label={`Resume version ${r.version} (PDF)`} />)}
                      {exportedLetters.map((l) => <Checkbox key={l.id} checked={!!att[l.id]} onChange={(v) => setAtt({ ...att, [l.id]: v })} label={`Cover letter from ${fmtDate(l.created_at)} (PDF)`} />)}
                    </div>
                  )}
                </div>
              )}
              <div className="sm:col-span-2"><Button type="submit" loading={create.isPending}><Mail className="size-4" aria-hidden /> Draft email</Button></div>
            </form>
          </Card>
          {did ? <DraftEditor key={did} id={did} /> : <EmptyState title="No draft open" body="Create a draft above, or open one from your history." icon={<Mail className="size-5" />} />}
        </div>

        <aside className="space-y-5">
          <Card className="p-4">
            <p className="text-[14px] font-semibold">Sending today</p>
            <p className="mt-1 text-[26px] font-semibold tabular-nums">{drafts.data?.sent_today ?? 0}<span className="text-[15px] font-normal text-steel"> of {drafts.data?.daily_limit ?? 5}</span></p>
            <p className="text-[12.5px] text-steel">A daily limit protects your mailbox and keeps outreach personal.</p>
          </Card>
          <Card className="p-4">
            <p className="mb-2 text-[14px] font-semibold">History</p>
            {drafts.isPending ? <LoadingBlock rows={2} /> : (drafts.data?.drafts ?? []).length === 0 ? <p className="text-[13.5px] text-steel">No emails yet.</p> : (
              <ul className="space-y-1">
                {(drafts.data?.drafts ?? []).slice(0, 15).map((d) => (
                  <li key={d.id}>
                    <button onClick={() => go(d.opportunity_id ?? "", d.id)} className={`w-full rounded-lg px-2.5 py-2 text-left hover:bg-neutral-soft ${d.id === did ? "bg-accent-soft" : ""}`}>
                      <p className="truncate text-[13.5px] font-medium">{d.subject || "(no subject)"}</p>
                      <p className="truncate text-[12px] text-steel">{d.recipient || "No recipient yet"}</p>
                      <Badge tone={statusTone(d.status)} className="mt-1">{pretty(d.status)}</Badge>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </aside>
      </div>
      <div className="mt-8"><EmailConnect /></div>
    </>
  );
}

function DraftEditor({ id }: { id: string }) {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["draft", id], queryFn: () => api.get<Draft>(`/outreach/drafts/${id}`) });
  const [edit, setEdit] = useState<Partial<Draft>>({});
  const [confirming, setConfirming] = useState(false);
  const [risk, setRisk] = useState(false);
  const [needsRisk, setNeedsRisk] = useState(false);
  const refresh = () => { qc.invalidateQueries({ queryKey: ["draft", id] }); qc.invalidateQueries({ queryKey: ["drafts"] }); };

  const save = useMutation({ mutationFn: () => api.put<Draft>(`/outreach/drafts/${id}`, { recipient: edit.recipient, recipient_source: edit.recipient_source, subject: edit.subject, body: edit.body }), onSuccess: () => { setEdit({}); refresh(); toast.success("Draft saved."); }, onError: (e) => toast.error(errorText(e)) });
  const send = useMutation({
    mutationFn: () => api.post<Draft>(`/outreach/drafts/${id}/approve-and-send`, { acknowledge_risk: risk }),
    onSuccess: (d) => { setConfirming(false); refresh(); if (d.status === "SENT") toast.success("Email sent."); else toast.error(d.error || "The email was not sent."); },
    onError: (e) => { if (e instanceof ApiError && /risk/i.test(e.message)) setNeedsRisk(true); toast.error(errorText(e)); },
  });
  const mailto = useMutation({ mutationFn: () => api.post<{ url: string; message: string }>(`/outreach/drafts/${id}/mailto`), onSuccess: (r) => { refresh(); toast.success(r.message); window.location.href = r.url; }, onError: (e) => toast.error(errorText(e)) });
  const cancel = useMutation({ mutationFn: () => api.del(`/outreach/drafts/${id}`), onSuccess: () => { refresh(); toast.success("Draft cancelled."); }, onError: (e) => toast.error(errorText(e)) });
  const recon = useMutation({ mutationFn: (outcome: "sent" | "not_sent") => api.post<Draft>(`/outreach/drafts/${id}/reconcile`, { outcome }), onSuccess: refresh, onError: (e) => toast.error(errorText(e)) });

  if (q.isPending) return <LoadingBlock rows={3} />;
  if (q.isError || !q.data) return <ErrorState message={errorText(q.error)} onRetry={() => q.refetch()} />;
  const d = { ...q.data, ...edit } as Draft;
  const locked = ["SENT", "SENDING", "SEND_STATUS_UNKNOWN", "CANCELLED"].includes(q.data.status);
  const dirty = Object.keys(edit).length > 0;
  const field = <K extends keyof Draft>(k: K) => ({ value: (d[k] as string) ?? "", disabled: locked, onChange: (e: { target: { value: string } }) => setEdit({ ...edit, [k]: e.target.value }) });

  return (
    <Card>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-[19px] font-semibold">Draft</h2>
        <Badge tone={statusTone(q.data.status)}>{pretty(q.data.status)}</Badge>
      </div>
      <Notice kind={q.data.status === "SENT" ? "success" : q.data.status === "FAILED" || q.data.status === "SEND_STATUS_UNKNOWN" ? "warn" : "info"}>{q.data.status_note}{q.data.error ? ` ${q.data.error}` : ""}</Notice>
      <div className="mt-4 grid gap-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="To"><Input type="email" {...field("recipient")} /></Field>
          <Field label="Where this address came from"><Input {...field("recipient_source")} /></Field>
        </div>
        <Field label="Subject"><Input {...field("subject")} /></Field>
        <Field label="Message"><Textarea {...field("body")} className="min-h-64" /></Field>
        {q.data.attachments.length > 0 && <p className="flex items-center gap-1.5 text-[13.5px] text-steel"><Paperclip className="size-4" aria-hidden /> {q.data.attachments.length} attachment(s) will be included once they are reviewed and exported.</p>}
        {q.data.generated_by !== "template" && <p className="text-[12.5px] text-steel">Wording assisted by AI and checked against your facts. Read it before sending.</p>}
      </div>

      {q.data.status === "SEND_STATUS_UNKNOWN" && (
        <div className="mt-4 flex flex-wrap items-center gap-2 text-[14px]">
          <span>Check your Sent folder, then tell HireCheck what happened:</span>
          <Button size="sm" variant="secondary" onClick={() => recon.mutate("sent")}>It was sent</Button>
          <Button size="sm" variant="secondary" onClick={() => recon.mutate("not_sent")}>It was not sent</Button>
        </div>
      )}

      {!locked && (
        <div className="mt-5 flex flex-wrap items-center gap-2">
          {dirty && <Button variant="secondary" onClick={() => save.mutate()} loading={save.isPending}>Save changes</Button>}
          <Button onClick={() => setConfirming(true)} disabled={dirty || !q.data.recipient}><Send className="size-4" aria-hidden /> Approve and send</Button>
          <Button variant="secondary" onClick={() => mailto.mutate()} disabled={dirty}>Open in my email app</Button>
          <Button variant="ghost" onClick={() => cancel.mutate()}>Cancel draft</Button>
        </div>
      )}
      {dirty && <p className="mt-2 text-[13px] text-warn">Save your changes before sending.</p>}

      {confirming && !locked && (
        <div role="dialog" aria-label="Confirm sending" className="mt-5 rounded-xl border-2 border-ink p-5">
          <p className="text-[16px] font-semibold">Send this email now?</p>
          <dl className="mt-3 grid gap-1 text-[14.5px]">
            <div className="flex gap-2"><dt className="w-20 shrink-0 text-steel">To</dt><dd className="break-all font-medium">{q.data.recipient}</dd></div>
            <div className="flex gap-2"><dt className="w-20 shrink-0 text-steel">Source</dt><dd>{q.data.recipient_source}</dd></div>
            <div className="flex gap-2"><dt className="w-20 shrink-0 text-steel">Subject</dt><dd>{q.data.subject}</dd></div>
            <div className="flex gap-2"><dt className="w-20 shrink-0 text-steel">Files</dt><dd>{q.data.attachments.length ? `${q.data.attachments.length} attachment(s)` : "None"}</dd></div>
          </dl>
          <p className="mt-3 text-[13px] text-steel">This approves this one email only. It cannot be undone once sent.</p>
          {needsRisk && <div className="mt-3"><Checkbox checked={risk} onChange={setRisk} label="This opportunity has serious risk signals. I understand and still want to contact this sender." /></div>}
          <div className="mt-4 flex gap-2">
            <Button onClick={() => send.mutate()} loading={send.isPending} disabled={needsRisk && !risk}>Approve and send</Button>
            <Button variant="ghost" onClick={() => setConfirming(false)}>Go back</Button>
          </div>
        </div>
      )}
    </Card>
  );
}
