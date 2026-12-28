"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarClock, ExternalLink, LayoutGrid, X } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { PageGuide } from "@/components/PageGuide";
import { useToast } from "@/components/Providers";
import { Badge, Button, Card, EmptyState, ErrorState, Field, Input, LoadingBlock, Notice, PageHeader, SectionTitle, Select, Tabs, Textarea } from "@/components/ui";
import { api, errorText } from "@/lib/api";
import { keys, useApplications } from "@/lib/hooks";
import type { Application } from "@/lib/types";
import { fmtDate, pretty, statusTone, verdictTone } from "@/lib/utils";

const COLUMNS: { title: string; statuses: string[] }[] = [
  { title: "Discovered", statuses: ["DRAFT", "DISCOVERED", "VERIFYING", "MATCHED"] },
  { title: "Needs attention", statuses: ["NEEDS_REVIEW", "HIGH_RISK", "FAILED"] },
  { title: "Ready", statuses: ["PREPARATION_READY", "AWAITING_APPROVAL", "HANDOFF_READY"] },
  { title: "Applied", statuses: ["SUBMITTED", "EMAILED", "USER_CONFIRMED_SUBMITTED"] },
  { title: "In progress", statuses: ["INTERVIEW", "OFFER"] },
  { title: "Closed", statuses: ["REJECTED", "WITHDRAWN", "CANCELLED"] },
];
const SETTABLE = ["DRAFT", "DISCOVERED", "NEEDS_REVIEW", "MATCHED", "PREPARATION_READY", "USER_CONFIRMED_SUBMITTED", "INTERVIEW", "OFFER", "REJECTED", "WITHDRAWN", "CANCELLED"];

export default function ApplicationsPage() {
  const q = useApplications();
  const [view, setView] = useState<"board" | "list">("board");
  const [filter, setFilter] = useState("");
  const [openId, setOpenId] = useState<string | null>(null);
  const rows = (q.data?.applications ?? []).filter((a) => !filter || `${a.company} ${a.role}`.toLowerCase().includes(filter.toLowerCase()));

  return (
    <>
      <PageHeader title="Application tracker" desc="Every application, its evidence, its pack and its timeline. HireCheck keeps handed-off applications separate from ones that were actually submitted." />
      <PageGuide id="tracker" />
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <div className="w-full max-w-xs"><Input aria-label="Search applications" placeholder="Search by company or role" value={filter} onChange={(e) => setFilter(e.target.value)} /></div>
        <Tabs<"board" | "list"> value={view} onChange={setView} tabs={[{ id: "board", label: "Board" }, { id: "list", label: "List" }]} />
      </div>
      {q.isPending ? <LoadingBlock rows={4} /> : q.isError ? <ErrorState message={errorText(q.error)} onRetry={() => q.refetch()} /> : rows.length === 0 ? (
        <EmptyState title="No applications tracked" body="Track an opportunity from its verification report, from Discover, or let the agent prepare some." icon={<LayoutGrid className="size-5" />} action={<Link href="/discover" className="inline-flex h-10 items-center rounded-lg bg-ink px-4 text-sm font-medium text-white">Discover jobs</Link>} />
      ) : view === "board" ? (
        <div className="-mx-4 overflow-x-auto px-4 pb-3 sm:-mx-6 sm:px-6 lg:mx-0 lg:px-0">
          <div className="grid min-w-[62rem] grid-cols-6 gap-3">
            {COLUMNS.map((c) => {
              const cards = rows.filter((a) => c.statuses.includes(a.status));
              return (
                <section key={c.title} aria-label={c.title} className="rounded-xl bg-neutral-soft/70 p-2.5">
                  <p className="mb-2 flex items-center justify-between px-1 text-[13px] font-semibold">{c.title}<span className="text-steel">{cards.length}</span></p>
                  <ul className="space-y-2">{cards.map((a) => <li key={a.id}><Mini a={a} onOpen={() => setOpenId(a.id)} /></li>)}</ul>
                </section>
              );
            })}
          </div>
        </div>
      ) : (
        <Card className="overflow-x-auto p-0">
          <table className="w-full min-w-[40rem] text-left text-[14px]">
            <thead className="border-b border-line text-[12.5px] text-steel"><tr><th className="px-4 py-3 font-medium">Role</th><th className="px-4 py-3 font-medium">Status</th><th className="px-4 py-3 font-medium">Credibility</th><th className="px-4 py-3 font-medium">Match</th><th className="px-4 py-3 font-medium">Follow-up</th></tr></thead>
            <tbody className="divide-y divide-line">
              {rows.map((a) => (
                <tr key={a.id} className="cursor-pointer hover:bg-neutral-soft/60" onClick={() => setOpenId(a.id)}>
                  <td className="px-4 py-3"><button className="text-left font-medium hover:underline" onClick={() => setOpenId(a.id)}>{a.role}</button><p className="text-[12.5px] text-steel">{a.company}</p></td>
                  <td className="px-4 py-3"><Badge tone={statusTone(a.status)}>{pretty(a.status)}</Badge></td>
                  <td className="px-4 py-3">{a.credibility_verdict ? <Badge tone={verdictTone(a.credibility_verdict)}>{a.credibility_score === null ? "No score" : Math.round(a.credibility_score)}</Badge> : "—"}</td>
                  <td className="px-4 py-3 tabular-nums">{a.match_score === null ? "—" : Math.round(a.match_score)}</td>
                  <td className="px-4 py-3 text-steel">{fmtDate(a.followup_at) || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
      {openId && <Detail id={openId} onClose={() => setOpenId(null)} />}
    </>
  );
}

function Mini({ a, onOpen }: { a: Application; onOpen: () => void }) {
  return (
    <button onClick={onOpen} className="w-full rounded-lg border border-line bg-surface p-3 text-left transition-colors hover:border-line-strong">
      <p className="text-[14px] leading-snug font-medium">{a.role}</p>
      <p className="truncate text-[12.5px] text-steel">{a.company}</p>
      <div className="mt-2 flex flex-wrap gap-1.5">
        <Badge tone={statusTone(a.status)}>{pretty(a.status)}</Badge>
        {a.match_score !== null && <Badge tone="neutral">Match {Math.round(a.match_score)}</Badge>}
      </div>
    </button>
  );
}

function Detail({ id, onClose }: { id: string; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["application", id], queryFn: () => api.get<Application>(`/applications/${id}`) });
  const [notes, setNotes] = useState<string | null>(null);
  const refresh = () => { qc.invalidateQueries({ queryKey: ["application", id] }); qc.invalidateQueries({ queryKey: keys.applications }); qc.invalidateQueries({ queryKey: ["approvals"] }); qc.invalidateQueries({ queryKey: ["reminders"] }); };
  const patch = useMutation({ mutationFn: (b: Record<string, unknown>) => api.patch(`/applications/${id}`, b), onSuccess: () => { setNotes(null); refresh(); toast.success("Saved."); }, onError: (e) => toast.error(errorText(e)) });
  const prepare = useMutation({ mutationFn: () => api.post(`/applications/${id}/prepare`), onSuccess: () => { refresh(); toast.success("Pack prepared."); }, onError: (e) => toast.error(errorText(e)) });
  const submit = useMutation({ mutationFn: () => api.post<{ message: string }>(`/applications/${id}/submit`, {}), onSuccess: (r) => { refresh(); toast.success(r.message); }, onError: (e) => toast.error(errorText(e)) });
  const confirm = useMutation({ mutationFn: () => api.post(`/applications/${id}/confirm-submitted`), onSuccess: () => { refresh(); toast.success("Recorded as submitted by you."); }, onError: (e) => toast.error(errorText(e)) });
  const del = useMutation({ mutationFn: () => api.del(`/applications/${id}`), onSuccess: () => { refresh(); onClose(); }, onError: (e) => toast.error(errorText(e)) });

  const a = q.data;
  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-ink/35" onClick={onClose}>
      <aside role="dialog" aria-label="Application details" className="h-full w-full max-w-xl overflow-y-auto bg-paper p-5 shadow-2xl sm:p-7" onClick={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-start justify-between gap-3">
          <div className="min-w-0">
            <h2 className="text-[22px] font-semibold">{a?.role ?? "Application"}</h2>
            <p className="text-steel">{a?.company}</p>
          </div>
          <button aria-label="Close" onClick={onClose} className="grid size-9 place-items-center rounded-lg border border-line-strong bg-surface"><X className="size-4" /></button>
        </div>
        {q.isPending ? <LoadingBlock rows={3} /> : q.isError || !a ? <ErrorState message={errorText(q.error)} onRetry={() => q.refetch()} /> : (
          <div className="space-y-5">
            <Card className="p-4">
              <div className="flex flex-wrap items-center gap-2"><Badge tone={statusTone(a.status)}>{pretty(a.status)}</Badge>{a.submission_mode && <Badge tone="neutral">Mode: {a.submission_mode}</Badge>}</div>
              {a.status_note && <p className="mt-2 text-[14px]">{a.status_note}</p>}
              <dl className="mt-3 grid grid-cols-2 gap-3 text-[14px]">
                <div><dt className="text-steel">Credibility</dt><dd className="font-medium">{a.credibility_verdict || "Not verified"}{a.credibility_score !== null && ` · ${Math.round(a.credibility_score)}`}</dd></div>
                <div><dt className="text-steel">Match</dt><dd className="font-medium">{a.match_score === null ? "—" : Math.round(a.match_score)}</dd></div>
                {a.external_id && <div><dt className="text-steel">Employer reference</dt><dd className="font-medium break-all">{a.external_id}</dd></div>}
                {a.applied_at && <div><dt className="text-steel">Applied</dt><dd className="font-medium">{fmtDate(a.applied_at)}</dd></div>}
              </dl>
              <div className="mt-3 flex flex-wrap gap-2">
                <Link href={`/verify?opportunity=${a.opportunity_id}`} className="text-[13.5px] text-blue underline underline-offset-2">Verification report</Link>
                {a.official_url && <a href={a.official_url} target="_blank" rel="noopener noreferrer nofollow" className="inline-flex items-center gap-1 text-[13.5px] text-blue underline underline-offset-2">Official page <ExternalLink className="size-3" aria-hidden /></a>}
              </div>
            </Card>

            <Card className="p-4">
              <SectionTitle hint="Resume, cover letter and answers drawn only from your confirmed profile.">Application pack</SectionTitle>
              {a.resume_version_id ? (
                <ul className="space-y-1.5 text-[14px]">
                  <li><Link className="text-blue underline" href={`/resume-studio?opportunity=${a.opportunity_id}&resume=${a.resume_version_id}`}>Open the resume</Link> (review and export it before sending)</li>
                  {a.cover_letter_id && <li><Link className="text-blue underline" href={`/resume-studio?opportunity=${a.opportunity_id}`}>Open the cover letter</Link></li>}
                  {a.email_draft_id && <li><Link className="text-blue underline" href={`/outreach?opportunity=${a.opportunity_id}&draft=${a.email_draft_id}`}>Open the email draft</Link></li>}
                </ul>
              ) : <p className="text-[14px] text-steel">Not prepared yet.</p>}
              {(a.answers?.needs_your_confirmation ?? []).length > 0 && (
                <div className="mt-3"><Notice kind="warn" title="Only you can answer these"><ul className="list-disc pl-5">{(a.answers?.needs_your_confirmation ?? []).map((x) => <li key={x}>{x}</li>)}</ul></Notice></div>
              )}
              <div className="mt-3 flex flex-wrap gap-2">
                <Button size="sm" variant="secondary" onClick={() => prepare.mutate()} loading={prepare.isPending}>{a.resume_version_id ? "Refresh pack" : "Prepare pack"}</Button>
                {a.resume_version_id && !["SUBMITTED", "EMAILED", "USER_CONFIRMED_SUBMITTED"].includes(a.status) && <Button size="sm" onClick={() => submit.mutate()} loading={submit.isPending}>Request approval to apply</Button>}
              </div>
              {(a.approvals ?? []).filter((x) => x.status === "PENDING").length > 0 && <p className="mt-3 text-[13.5px]">Waiting in the <Link className="text-blue underline" href="/approvals">Approval queue</Link>.</p>}
            </Card>

            {a.status === "HANDOFF_READY" && (
              <Notice kind="info" title="Finish on the employer’s site">
                You submit on the official page yourself. Once you have, confirm it here so the tracker is accurate.
                <div className="mt-2"><Button size="sm" onClick={() => confirm.mutate()} loading={confirm.isPending}>I submitted it</Button></div>
              </Notice>
            )}

            <Card className="p-4">
              <SectionTitle>Status, notes and follow-up</SectionTitle>
              <div className="grid gap-3">
                <Field label="Status">
                  <Select value={a.status} onChange={(e) => patch.mutate({ status: e.target.value })}>
                    {!SETTABLE.includes(a.status) && <option value={a.status}>{pretty(a.status)} (set by HireCheck)</option>}
                    {SETTABLE.map((s) => <option key={s} value={s}>{pretty(s)}</option>)}
                  </Select>
                </Field>
                <Field label="Follow-up date"><div className="flex gap-2"><Input type="date" defaultValue={a.followup_at?.slice(0, 10) ?? ""} onChange={(e) => e.target.value && patch.mutate({ followup_at: new Date(e.target.value + "T09:00:00").toISOString() })} />{a.followup_at && <Button variant="ghost" size="sm" onClick={() => patch.mutate({ clear_followup: true })}>Clear</Button>}</div></Field>
                <Field label="Notes"><Textarea value={notes ?? a.notes} onChange={(e) => setNotes(e.target.value)} /></Field>
                {notes !== null && <div><Button size="sm" onClick={() => patch.mutate({ notes })} loading={patch.isPending}>Save notes</Button></div>}
              </div>
            </Card>

            <Card className="p-4">
              <SectionTitle>Timeline</SectionTitle>
              {(a.timeline ?? []).length === 0 ? <p className="text-[14px] text-steel">No events yet.</p> : (
                <ol className="space-y-2.5">
                  {(a.timeline ?? []).map((e, i) => (
                    <li key={i} className="flex gap-3 text-[14px]">
                      <CalendarClock className="mt-0.5 size-4 shrink-0 text-steel" aria-hidden />
                      <div><p><b>{pretty(e.event)}</b> <span className="text-steel">· {e.actor} · {fmtDate(e.at, true)}</span></p>{e.detail && <p className="text-[13px] text-steel">{e.detail}</p>}</div>
                    </li>
                  ))}
                </ol>
              )}
            </Card>
            <div className="flex justify-end"><Button variant="ghost" size="sm" onClick={() => del.mutate()}>Remove from tracker</Button></div>
          </div>
        )}
      </aside>
    </div>
  );
}
