"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, FileCheck2, Sparkles } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { AiToggle } from "@/components/AiToggle";
import { PageGuide } from "@/components/PageGuide";
import { useToast } from "@/components/Providers";
import { Badge, Button, Card, Checkbox, EmptyState, ErrorState, Field, LoadingBlock, Notice, PageHeader, SectionTitle, Select, Textarea } from "@/components/ui";
import { api, errorText } from "@/lib/api";
import { useOpportunities } from "@/lib/hooks";
import type { Letter, Resume, ResumeContent } from "@/lib/types";
import { fmtDate } from "@/lib/utils";

export default function ResumeStudioPage() {
  return (
    <Suspense fallback={<LoadingBlock rows={3} />}>
      <Studio />
    </Suspense>
  );
}

function Studio() {
  const router = useRouter();
  const params = useSearchParams();
  const oppId = params.get("opportunity") ?? "";
  const rid = params.get("resume") ?? "";
  const opps = useOpportunities();
  const qc = useQueryClient();
  const toast = useToast();
  const [useAi, setUseAi] = useState(false);
  const nav = (o: string, r = "") => router.push(`/resume-studio?${new URLSearchParams({ ...(o ? { opportunity: o } : {}), ...(r ? { resume: r } : {}) }).toString()}`);

  const versions = useQuery({ queryKey: ["resumes", oppId], queryFn: () => api.get<Resume[]>(`/resumes${oppId ? `?opportunity_id=${oppId}` : ""}`) });
  const gen = useMutation({
    mutationFn: () => api.post<Resume>("/resumes/generate", { opportunity_id: oppId || null, use_ai: useAi }),
    onSuccess: (r) => { qc.invalidateQueries({ queryKey: ["resumes"] }); toast.success("Resume draft created from your confirmed profile."); nav(oppId, r.id); },
    onError: (e) => toast.error(errorText(e)),
  });

  const list = (versions.data ?? []).filter((r) => (oppId ? r.opportunity_id === oppId : r.opportunity_id === null));

  return (
    <>
      <PageHeader title="Resume builder" desc="Build a personalised resume and cover letter for a specific role using only facts you have confirmed. Nothing is added that is not in your profile." />
      <PageGuide id="resume" />
      <Card className="mb-6">
        <div className="grid gap-4 sm:grid-cols-[1fr_auto] sm:items-end">
          <Field label="Tailor for">
            <Select value={oppId} onChange={(e) => nav(e.target.value)}>
              <option value="">General resume (no specific job)</option>
              {(opps.data ?? []).map((o) => <option key={o.id} value={o.id}>{o.role || "Untitled"} — {o.company || "Unknown employer"}</option>)}
            </Select>
          </Field>
          <Button onClick={() => gen.mutate()} loading={gen.isPending}><Sparkles className="size-4" aria-hidden /> Generate draft</Button>
        </div>
        <div className="mt-3"><AiToggle checked={useAi} onChange={setUseAi} what="Personalise with AI: a summary for this role and sharper bullet points" /></div>
      </Card>

      <div className="grid gap-6 lg:grid-cols-[16rem_minmax(0,1fr)]">
        <div className="space-y-5">
          <Card className="p-4">
            <p className="mb-2 text-[14px] font-semibold">Versions</p>
            {versions.isPending ? <LoadingBlock rows={2} /> : list.length === 0 ? <p className="text-[13.5px] text-steel">No versions yet for this selection.</p> : (
              <ul className="space-y-1">
                {list.map((r) => (
                  <li key={r.id}>
                    <button onClick={() => nav(oppId, r.id)} className={`w-full rounded-lg px-2.5 py-2 text-left hover:bg-neutral-soft ${r.id === rid ? "bg-accent-soft" : ""}`}>
                      <p className="text-[14px] font-medium">Version {r.version}</p>
                      <p className="text-[12.5px] text-steel">{fmtDate(r.created_at)}</p>
                      <Badge tone={r.has_pdf ? "good" : r.factual_reviewed ? "blue" : "warn"} className="mt-1">{r.has_pdf ? "Exported" : r.factual_reviewed ? "Reviewed" : "Needs review"}</Badge>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
        <div className="min-w-0 space-y-6">
          {rid ? <ResumeView key={rid} id={rid} /> : <EmptyState title="No resume open" body="Generate a draft, or pick a version on the left." icon={<FileCheck2 className="size-5" />} />}
          {oppId && <LetterSection oppId={oppId} />}
        </div>
      </div>
    </>
  );
}

function ResumeView({ id }: { id: string }) {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["resume", id], queryFn: () => api.get<Resume>(`/resumes/${id}`) });
  const opps = useOpportunities();
  const [content, setContent] = useState<ResumeContent | null>(null);
  const [ack, setAck] = useState(false);
  const refresh = () => { qc.invalidateQueries({ queryKey: ["resume", id] }); qc.invalidateQueries({ queryKey: ["resumes"] }); };

  const save = useMutation({ mutationFn: (c: ResumeContent) => api.put<Resume>(`/resumes/${id}`, { content: c }), onSuccess: () => { setContent(null); setAck(false); refresh(); toast.success("Edits saved. Review it again before exporting."); }, onError: (e) => toast.error(errorText(e)) });
  const review = useMutation({ mutationFn: () => api.post(`/resumes/${id}/review`), onSuccess: () => { refresh(); toast.success("Marked as factually reviewed."); }, onError: (e) => toast.error(errorText(e)) });
  const exp = useMutation({ mutationFn: () => api.post(`/resumes/${id}/export`), onSuccess: () => { refresh(); toast.success("Exported as DOCX and PDF."); }, onError: (e) => toast.error(errorText(e)) });

  if (q.isPending) return <LoadingBlock rows={4} />;
  if (q.isError || !q.data?.content) return <ErrorState message={errorText(q.error)} onRetry={() => q.refetch()} />;
  const r = q.data;
  const c = content ?? r.content!;
  const opp = (opps.data ?? []).find((o) => o.id === r.opportunity_id);
  const have = new Set([...c.skills.flatMap((g) => g.items), ...c.projects.flatMap((p) => p.technologies)].map((s) => s.toLowerCase()));
  const asked = opp ? [...new Set([...opp.required_skills, ...opp.preferred_skills])] : [];
  const matched = asked.filter((s) => have.has(s.toLowerCase()));
  const edit = (patch: Partial<ResumeContent>) => setContent({ ...c, ...patch });
  const setBullet = (sec: "experience" | "projects", i: number, j: number, text: string) =>
    edit({ [sec]: c[sec].map((e, a) => (a === i ? { ...e, bullets: e.bullets.map((b, bi) => (bi === j ? { ...b, text } : b)) } : e)) } as Partial<ResumeContent>);

  return (
    <div className="space-y-5">
      {r.warnings.length > 0 && <Notice kind="warn" title="Read before using">{<ul className="list-disc pl-5">{r.warnings.map((w) => <li key={w}>{w}</li>)}</ul>}</Notice>}
      {asked.length > 0 && (
        <Card>
          <SectionTitle hint="Skills named in the job ad, compared with this resume. Missing ones are shown to you and never added.">Fit for this job: {matched.length} of {asked.length} skills</SectionTitle>
          <div className="flex flex-wrap gap-1.5">{asked.map((s) => <Badge key={s} tone={matched.includes(s) ? "good" : "neutral"}>{matched.includes(s) ? "Has" : "Missing"}: {s}</Badge>)}</div>
        </Card>
      )}
      <Card>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-[19px] font-semibold">{r.title || "Resume"} · version {r.version}</h2>
            <p className="text-[13.5px] text-steel">Wording: {r.generated_by === "template" ? "your own words, reordered for the role" : `AI-tightened (${r.generated_by.replace("template+", "")}) and checked against your facts`}</p>
          </div>
          <div className="flex gap-2">{content && <><Button size="sm" onClick={() => save.mutate(content)} loading={save.isPending}>Save edits</Button><Button size="sm" variant="ghost" onClick={() => setContent(null)}>Discard</Button></>}</div>
        </div>

        <div className="mt-5 rounded-lg border border-line bg-white p-5 sm:p-7">
          <p className="text-[22px] font-semibold">{c.header.name}</p>
          {c.headline && <p className="text-[14px] text-steel">{c.headline}</p>}
          <p className="mt-1 text-[13px] break-words text-steel">{[c.header.email, c.header.phone, c.header.location, ...c.header.links].filter(Boolean).join("  ·  ")}</p>
          {(c.summary || content) && <PreviewBlock title="Summary"><Textarea value={c.summary} onChange={(e) => edit({ summary: e.target.value })} className="min-h-20 text-[14px]" /></PreviewBlock>}
          {c.skills.length > 0 && <PreviewBlock title="Skills">{c.skills.map((g) => <p key={g.category} className="text-[14px]"><b>{g.category}:</b> {g.items.join(", ")}</p>)}</PreviewBlock>}
          {c.experience.length > 0 && (
            <PreviewBlock title="Experience">
              {c.experience.map((e, i) => (
                <div key={e.id} className="mb-3">
                  <p className="text-[14.5px] font-medium">{[e.role, e.organisation].filter(Boolean).join(", ")} <span className="font-normal text-steel">{e.dates}</span></p>
                  {e.bullets.map((b, j) => <Textarea key={j} value={b.text} onChange={(ev) => setBullet("experience", i, j, ev.target.value)} className="mt-1 min-h-0 py-1.5 text-[14px]" rows={2} aria-label="Bullet" />)}
                </div>
              ))}
            </PreviewBlock>
          )}
          {c.projects.length > 0 && (
            <PreviewBlock title="Projects">
              {c.projects.map((p, i) => (
                <div key={p.id} className="mb-3">
                  <p className="text-[14.5px] font-medium">{p.name}</p>
                  {p.technologies.length > 0 && <p className="text-[13px] text-steel">Technologies: {p.technologies.join(", ")}</p>}
                  {p.bullets.map((b, j) => <Textarea key={j} value={b.text} onChange={(ev) => setBullet("projects", i, j, ev.target.value)} className="mt-1 min-h-0 py-1.5 text-[14px]" rows={2} aria-label="Bullet" />)}
                </div>
              ))}
            </PreviewBlock>
          )}
          {c.education.length > 0 && <PreviewBlock title="Education">{c.education.map((e) => <p key={e.id} className="text-[14px]"><b>{[e.degree, e.field_of_study].filter(Boolean).join(", ") || e.institution}</b> {e.years}<br /><span className="text-steel">{e.institution}{e.grade ? ` — ${e.grade}` : ""}</span></p>)}</PreviewBlock>}
          {c.achievements.length > 0 && <PreviewBlock title="Certifications and achievements"><ul className="list-disc pl-5 text-[14px]">{c.achievements.map((a) => <li key={a.id}>{[a.title, a.issuer, a.year].filter(Boolean).join(" — ")}</li>)}</ul></PreviewBlock>}
        </div>
        <p className="mt-2 text-[12.5px] text-steel">Exports use a single-column layout with standard headings and selectable text, which applicant tracking systems read reliably.</p>
      </Card>

      <Card>
        <SectionTitle hint="Each section above came from one of these confirmed facts.">Facts used</SectionTitle>
        <ul className="flex flex-wrap gap-2">{(r.source_facts ?? []).map((f) => <li key={f.id + f.kind}><Badge tone="neutral" title={f.kind}>{f.label || f.kind}</Badge></li>)}</ul>
      </Card>

      <Card>
        <SectionTitle hint="Export is locked until you confirm the content is accurate. Editing resets the review.">Review and export</SectionTitle>
        {!r.factual_reviewed ? (
          <div className="space-y-3">
            <Checkbox checked={ack} onChange={setAck} label="I have read this resume and everything in it is true and in my own profile." />
            <Button onClick={() => review.mutate()} loading={review.isPending} disabled={!ack || !!content}>Mark as factually reviewed</Button>
            {content && <p className="text-[13px] text-warn">Save or discard your edits first.</p>}
          </div>
        ) : (
          <div className="flex flex-wrap items-center gap-3">
            <Badge tone="good">Factually reviewed {fmtDate(r.reviewed_at)}</Badge>
            <Button onClick={() => exp.mutate()} loading={exp.isPending}>{r.has_pdf ? "Re-export" : "Export DOCX and PDF"}</Button>
            {r.has_pdf && <a className="inline-flex h-10 items-center gap-2 rounded-lg border border-line-strong bg-surface px-4 text-sm font-medium hover:bg-neutral-soft" href={`/api/v1/resumes/${id}/download?format=pdf`}><Download className="size-4" aria-hidden /> PDF</a>}
            {r.has_docx && <a className="inline-flex h-10 items-center gap-2 rounded-lg border border-line-strong bg-surface px-4 text-sm font-medium hover:bg-neutral-soft" href={`/api/v1/resumes/${id}/download?format=docx`}><Download className="size-4" aria-hidden /> Word</a>}
          </div>
        )}
      </Card>
    </div>
  );
}

function PreviewBlock({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="mt-5">
      <p className="mb-1.5 border-b border-line pb-1 text-[12px] font-semibold tracking-wide text-steel uppercase">{title}</p>
      {children}
    </div>
  );
}

function LetterSection({ oppId }: { oppId: string }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [tone, setTone] = useState("professional");
  const [useAi, setUseAi] = useState(false);
  const [text, setText] = useState<Record<string, string>>({});
  const q = useQuery({ queryKey: ["letters", oppId], queryFn: () => api.get<Letter[]>(`/cover-letters?opportunity_id=${oppId}`) });
  const refresh = () => qc.invalidateQueries({ queryKey: ["letters", oppId] });
  const gen = useMutation({ mutationFn: () => api.post<Letter>("/cover-letters/generate", { opportunity_id: oppId, tone, use_ai: useAi }), onSuccess: (l) => { refresh(); l.warnings?.forEach((w) => toast.error(w)); toast.success("Cover letter drafted."); }, onError: (e) => toast.error(errorText(e)) });
  const save = useMutation({ mutationFn: (v: { id: string; content: string }) => api.put<Letter>(`/cover-letters/${v.id}`, { content: v.content }), onSuccess: () => { refresh(); toast.success("Saved."); }, onError: (e) => toast.error(errorText(e)) });
  const approve = useMutation({ mutationFn: (id: string) => api.post<Letter>(`/cover-letters/${id}/approve`), onSuccess: () => { refresh(); toast.success("Approved and exported."); }, onError: (e) => toast.error(errorText(e)) });
  const latest = (q.data ?? [])[0];

  return (
    <Card>
      <SectionTitle hint="Drafted from your confirmed facts. Edit freely, then approve to export.">Cover letter</SectionTitle>
      <div className="flex flex-wrap items-end gap-3">
        <Field label="Tone"><Select value={tone} onChange={(e) => setTone(e.target.value)}><option value="professional">Professional</option><option value="concise">Concise</option><option value="warm">Warm</option></Select></Field>
        <Button onClick={() => gen.mutate()} loading={gen.isPending}>{latest ? "Draft a new letter" : "Draft a cover letter"}</Button>
        <AiToggle checked={useAi} onChange={setUseAi} what="Write it with AI" />
      </div>
      {q.isPending ? <div className="mt-4"><LoadingBlock rows={1} /></div> : latest ? (
        <div className="mt-4 space-y-3">
          <Textarea value={text[latest.id] ?? latest.content} onChange={(e) => setText({ ...text, [latest.id]: e.target.value })} className="min-h-72 text-[14.5px]" aria-label="Cover letter" />
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="secondary" size="sm" onClick={() => save.mutate({ id: latest.id, content: text[latest.id] ?? latest.content })} loading={save.isPending} disabled={text[latest.id] === undefined}>Save edits</Button>
            <Button size="sm" onClick={() => approve.mutate(latest.id)} loading={approve.isPending} disabled={text[latest.id] !== undefined}>Approve and export</Button>
            {latest.approved_at && <Badge tone="good">Approved {fmtDate(latest.approved_at)}</Badge>}
            {latest.has_pdf && <a className="text-[13.5px] font-medium text-blue underline underline-offset-2" href={`/api/v1/cover-letters/${latest.id}/download?format=pdf`}>Download PDF</a>}
            {latest.has_docx && <a className="text-[13.5px] font-medium text-blue underline underline-offset-2" href={`/api/v1/cover-letters/${latest.id}/download?format=docx`}>Download Word</a>}
          </div>
        </div>
      ) : null}
    </Card>
  );
}
