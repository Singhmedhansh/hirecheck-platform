"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { BadgeCheck, ExternalLink } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { PageGuide } from "@/components/PageGuide";
import { useToast } from "@/components/Providers";
import { Badge, Button, Card, Checkbox, EmptyState, ErrorState, LoadingBlock, Notice, PageHeader, Tabs } from "@/components/ui";
import { ApiError, api, errorText } from "@/lib/api";
import { keys, useApprovals } from "@/lib/hooks";
import type { Approval } from "@/lib/types";
import { fmtDate, pretty, statusTone } from "@/lib/utils";

const KIND: Record<Approval["kind"], string> = { SEND_EMAIL: "Send an email", SUBMIT_APPLICATION: "Submit an application", OPEN_HANDOFF: "Open the official application" };

export default function ApprovalsPage() {
  const [tab, setTab] = useState<"PENDING" | "ALL">("PENDING");
  const q = useApprovals(tab);
  return (
    <>
      <PageHeader title="Approval queue" desc="Every email and application is held here until you approve that exact action. Approving one item never approves another." />
      <PageGuide id="approvals" />
      <Tabs<"PENDING" | "ALL"> value={tab} onChange={setTab} tabs={[{ id: "PENDING", label: "Waiting for you" }, { id: "ALL", label: "History" }]} />
      <div className="mt-5 space-y-4">
        {q.isPending ? <LoadingBlock rows={3} /> : q.isError ? <ErrorState message={errorText(q.error)} onRetry={() => q.refetch()} /> : (q.data ?? []).length === 0 ? (
          <EmptyState title={tab === "PENDING" ? "Nothing is waiting for approval" : "No approvals yet"} body="When the agent or the tracker proposes an email or an application, it appears here with every detail." icon={<BadgeCheck className="size-5" />} />
        ) : (q.data ?? []).map((a) => <ApprovalCard key={a.id} a={a} />)}
      </div>
    </>
  );
}

function ApprovalCard({ a }: { a: Approval }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [risk, setRisk] = useState(false);
  const [accurate, setAccurate] = useState(false);
  const [blocked, setBlocked] = useState("");
  const refresh = () => { qc.invalidateQueries({ queryKey: ["approvals"] }); qc.invalidateQueries({ queryKey: keys.applications }); qc.invalidateQueries({ queryKey: ["drafts"] }); };
  const p = a.payload as Record<string, unknown>;

  const approve = useMutation({
    mutationFn: () => api.post<Approval>(`/approvals/${a.id}/approve`, { acknowledge_risk: risk, confirmed_accurate: accurate }),
    onSuccess: (r) => {
      refresh();
      if (r.status === "EXECUTED") {
        toast.success(a.kind === "SEND_EMAIL" ? "Email sent." : a.kind === "OPEN_HANDOFF" ? "Official page opened. Submit there, then confirm in the tracker." : "Application submitted through the employer’s job board.");
        const url = (r.result as { url?: string }).url;
        if (a.kind === "OPEN_HANDOFF" && url) window.open(url, "_blank", "noopener,noreferrer");
      } else toast.error(String((r.result as { error?: string }).error ?? "This action did not complete. Nothing was resent."));
    },
    onError: (e) => {
      refresh();
      if (e instanceof ApiError && e.status === 409) setBlocked(e.message);
      toast.error(errorText(e));
    },
  });
  const reject = useMutation({ mutationFn: () => api.post(`/approvals/${a.id}/reject`), onSuccess: () => { refresh(); toast.success("Rejected. Nothing was done."); }, onError: (e) => toast.error(errorText(e)) });
  const pending = a.status === "PENDING";

  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="text-[12.5px] font-medium text-steel">{KIND[a.kind]}</p>
          <h2 className="text-[17px] font-semibold">{a.title}</h2>
        </div>
        <Badge tone={statusTone(a.status)}>{pretty(a.status)}</Badge>
      </div>

      <dl className="mt-4 grid gap-1.5 text-[14.5px]">
        {a.kind === "SEND_EMAIL" && (
          <>
            <Row k="To" v={String(p.to ?? "")} /> <Row k="Address source" v={String(p.source ?? "")} /> <Row k="Subject" v={String(p.subject ?? "")} />
            <Row k="Attachments" v={((p.attachments as string[]) ?? []).join(", ") || "None"} />
            {typeof p.resume_id === "string" && p.resume_id && <Row k="Resume" v={<Link className="text-blue underline" href={`/resume-studio?opportunity=${a.opportunity_id}&resume=${p.resume_id}`}>Read the attached resume</Link>} />}
            <details className="mt-1" open={a.status === "PENDING"}><summary className="cursor-pointer text-[13.5px] font-medium text-blue">Read the message</summary><pre className="mt-2 max-h-72 overflow-auto rounded-lg bg-neutral-soft p-3 font-sans text-[13.5px] whitespace-pre-wrap">{String(p.body ?? "")}</pre></details>
          </>
        )}
        {a.kind === "OPEN_HANDOFF" && (
          <>
            <Row k="Employer" v={String(p.company ?? "")} /> <Row k="Role" v={String(p.role ?? "")} />
            <Row k="Official page" v={<a className="inline-flex items-center gap-1 break-all text-blue underline" href={String(p.url ?? "#")} target="_blank" rel="noopener noreferrer nofollow">{String(p.url ?? "")} <ExternalLink className="size-3" aria-hidden /></a>} />
          </>
        )}
        {a.kind === "SUBMIT_APPLICATION" && (
          <>
            <Row k="Employer" v={String(p.company ?? "")} /> <Row k="Role" v={String(p.role ?? "")} />
            <Row k="Job board" v={`${pretty(String(p.provider ?? ""))} · board ${String(p.board ?? "")} · job ${String(p.job_id ?? "")}`} /> <Row k="Files" v={((p.attachments as string[]) ?? []).join(", ")} />
          </>
        )}
        {typeof p.note === "string" && <p className="mt-1 text-[13px] text-steel">{String(p.note)}</p>}
      </dl>

      {pending && (
        <div className="mt-5 space-y-3">
          {blocked && <Notice kind="warn" title="Held back">{blocked}</Notice>}
          {blocked && /risk|evidence|concerns|verification/i.test(blocked) && <Checkbox checked={risk} onChange={setRisk} label="I have read the verification report and I understand the risk. Proceed with this one action." />}
          {a.kind === "SEND_EMAIL" && <Checkbox checked={accurate} onChange={setAccurate} label="I have read this email and its attachments, and everything in them is true." />}
          <div className="flex flex-wrap items-center gap-2">
            <Button onClick={() => approve.mutate()} loading={approve.isPending} disabled={(a.kind === "SEND_EMAIL" && !accurate) || !!blocked && !risk && /risk|evidence|concerns|verification/i.test(blocked)}>
              {a.kind === "SEND_EMAIL" ? "Approve and send" : a.kind === "OPEN_HANDOFF" ? "Approve and open the official page" : "Approve and submit"}
            </Button>
            <Button variant="secondary" onClick={() => reject.mutate()} loading={reject.isPending}>Reject</Button>
            {a.application_id && <Link href="/applications" className="text-[13.5px] text-blue underline underline-offset-2">View the application pack</Link>}
          </div>
        </div>
      )}
      {!pending && (
        <p className="mt-4 text-[13px] text-steel">
          {a.status === "EXECUTED" ? "Done" : pretty(a.status)} {fmtDate(a.executed_at ?? a.decided_at, true)}.{" "}
          {typeof a.result?.error === "string" && a.result.error}
        </p>
      )}
    </Card>
  );
}

function Row({ k, v }: { k: string; v: React.ReactNode }) {
  return (
    <div className="flex gap-3"><dt className="w-28 shrink-0 text-steel">{k}</dt><dd className="min-w-0 font-medium break-words">{v}</dd></div>
  );
}
