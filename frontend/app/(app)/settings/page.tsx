"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useRouter } from "next/navigation";
import { Suspense, useState } from "react";
import { ConsentPanel } from "@/components/ConsentPanel";
import { EmailConnect } from "@/components/EmailConnect";
import { useToast } from "@/components/Providers";
import { Badge, Button, Card, ErrorState, Field, Input, LoadingBlock, Notice, PageHeader, SectionTitle } from "@/components/ui";
import { api, errorText } from "@/lib/api";
import { useMe } from "@/lib/hooks";
import type { ProviderStatus } from "@/lib/types";
import { fmtDate, pretty } from "@/lib/utils";
import { useSearchParams } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";

export default function SettingsPage() {
  return (
    <Suspense fallback={<LoadingBlock rows={3} />}>
      <Settings />
    </Suspense>
  );
}

const GMAIL_MESSAGES: Record<string, { kind: "success" | "warn" | "error"; text: string }> = {
  connected: { kind: "success", text: "Gmail is connected. HireCheck can now send emails you approve." },
  cancelled: { kind: "warn", text: "Gmail sign-in was cancelled. Nothing was connected." },
  invalid_state: { kind: "error", text: "That sign-in link expired or was not started here. Start again from the button below." },
  no_permission: { kind: "error", text: "Google did not grant permission to send. Try again and allow the sending permission." },
  failed: { kind: "error", text: "Google did not accept the sign-in. Try again." },
};

function Settings() {
  const me = useMe();
  const params = useSearchParams();
  const gmail = params.get("gmail");
  const msg = gmail ? GMAIL_MESSAGES[gmail] : undefined;
  return (
    <>
      <PageHeader title="Settings" desc="Your account, privacy controls and connections. AI and search are provided by the platform; you never need your own keys." />
      <div className="space-y-6">
        {msg && <Notice kind={msg.kind}>{msg.text}</Notice>}
        <AccountCard name={me.data?.name ?? ""} email={me.data?.email ?? ""} />
        <ConsentPanel />
        <EmailConnect />
        <AtsCard />
        <ProvidersCard />
        <DataCard />
      </div>
    </>
  );
}

function AccountCard({ name, email }: { name: string; email: string }) {
  const toast = useToast();
  const [cur, setCur] = useState("");
  const [next, setNext] = useState("");
  const change = useMutation({
    mutationFn: () => api.post("/auth/change-password", { current_password: cur, new_password: next }),
    onSuccess: () => { toast.success("Password updated. Other devices were signed out."); setCur(""); setNext(""); },
    onError: (e) => toast.error(errorText(e)),
  });
  return (
    <Card>
      <SectionTitle>Account</SectionTitle>
      <p className="text-[14.5px]"><b>{name}</b> · {email}</p>
      <form className="mt-4 grid gap-3 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); change.mutate(); }}>
        <Field label="Current password"><Input type="password" autoComplete="current-password" value={cur} onChange={(e) => setCur(e.target.value)} /></Field>
        <Field label="New password" hint="At least 10 characters, with upper and lower case letters and a number."><Input type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} /></Field>
        <div className="sm:col-span-2"><Button type="submit" variant="secondary" loading={change.isPending} disabled={!cur || next.length < 10}>Change password</Button></div>
      </form>
    </Card>
  );
}

function AtsCard() {
  const toast = useToast();
  const q = useQuery({ queryKey: ["ats"], queryFn: () => api.get<{ connections: { provider: string; status: string }[]; note: string }>("/ats/connections") });
  const qc = useQueryClient();
  const [provider, setProvider] = useState<"greenhouse" | "lever">("greenhouse");
  const [key, setKey] = useState("");
  const save = useMutation({ mutationFn: () => api.put(`/ats/connections/${provider}`, { api_key: key }), onSuccess: () => { setKey(""); qc.invalidateQueries({ queryKey: ["ats"] }); toast.success("Saved and encrypted."); }, onError: (e) => toast.error(errorText(e)) });
  const del = useMutation({ mutationFn: (p: string) => api.del(`/ats/connections/${p}`), onSuccess: () => qc.invalidateQueries({ queryKey: ["ats"] }) });
  return (
    <Card>
      <SectionTitle hint={q.data?.note ?? ""}>Employer application credentials (advanced)</SectionTitle>
      <p className="mb-3 text-[14px] text-steel">Most people never need this. Without a credential, HireCheck prepares your pack and opens the employer’s official page for you to submit.</p>
      <ul className="mb-3 space-y-1.5">{(q.data?.connections ?? []).map((c) => <li key={c.provider} className="flex items-center justify-between rounded-lg bg-neutral-soft px-3 py-2 text-[14px]"><span><b>{pretty(c.provider)}</b> credential saved</span><Button size="sm" variant="ghost" onClick={() => del.mutate(c.provider)}>Delete</Button></li>)}</ul>
      <form className="grid gap-3 sm:grid-cols-[10rem_1fr_auto] sm:items-end" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <Field label="Provider"><select className="h-10 w-full rounded-lg border border-line-strong bg-surface px-3 text-[15px]" value={provider} onChange={(e) => setProvider(e.target.value as "greenhouse" | "lever")}><option value="greenhouse">Greenhouse</option><option value="lever">Lever</option></select></Field>
        <Field label="Employer API key"><Input type="password" autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)} /></Field>
        <Button type="submit" variant="secondary" loading={save.isPending} disabled={key.length < 8}>Save</Button>
      </form>
    </Card>
  );
}

function ProvidersCard() {
  const q = useQuery({ queryKey: ["providers"], queryFn: () => api.get<ProviderStatus>("/providers/status") });
  if (q.isPending) return <LoadingBlock rows={2} />;
  if (q.isError || !q.data) return <ErrorState message={errorText(q.error)} onRetry={() => q.refetch()} />;
  const p = q.data;
  return (
    <Card>
      <SectionTitle hint={p.llm.note}>Platform services</SectionTitle>
      <div className="grid gap-5 md:grid-cols-2">
        <div>
          <p className="mb-2 text-[14px] font-semibold">AI providers (tried in this order)</p>
          <ul className="space-y-1.5 text-[14px]">
            {p.llm.providers.map((x) => <li key={x.name} className="flex items-center justify-between gap-2"><span><span className="capitalize">{x.name}</span>{x.model && <span className="text-steel"> · {x.model}</span>}</span><Badge tone={x.configured ? (x.available === false ? "risk" : "good") : "neutral"} title={x.detail}>{x.configured ? (x.available === false ? "Unavailable" : "Configured") : "Not configured"}</Badge></li>)}
            <li className="flex items-center justify-between"><span>Built-in rules and templates</span><Badge tone="good">Always available</Badge></li>
          </ul>
        </div>
        <div>
          <p className="mb-2 text-[14px] font-semibold">Search and other services</p>
          <ul className="space-y-1.5 text-[14px]">
            {Object.entries(p.search.configured).map(([k, v]) => <li key={k} className="flex justify-between capitalize"><span>{k} search</span><Badge tone={v ? "good" : "neutral"}>{v ? "Configured" : "Not configured"}</Badge></li>)}
            <li className="flex justify-between"><span>Screenshot OCR</span><Badge tone={p.ocr.available ? "good" : "neutral"} title={p.ocr.message}>{p.ocr.available ? "Available" : "Not installed"}</Badge></li>
            <li className="flex justify-between"><span>Gmail sign-in</span><Badge tone={p.email.gmail_oauth_configured ? "good" : "neutral"}>{p.email.gmail_oauth_configured ? "Set up" : "Not set up"}</Badge></li>
          </ul>
        </div>
      </div>
      <details className="mt-5 text-[13.5px]">
        <summary className="cursor-pointer font-medium">Recent provider activity</summary>
        {p.recent_events.length === 0 ? <p className="mt-2 text-steel">No provider calls yet.</p> : (
          <ul className="mt-2 space-y-1 text-steel">{p.recent_events.map((e, i) => <li key={i}>{fmtDate(e.at, true)} · {e.kind}/{e.provider} · {e.task || "request"} · <b className="text-ink">{e.outcome}</b>{e.detail ? ` — ${e.detail}` : ""}</li>)}</ul>
        )}
      </details>
    </Card>
  );
}

function DataCard() {
  const toast = useToast();
  const router = useRouter();
  const qc = useQueryClient();
  const [confirmData, setConfirmData] = useState("");
  const [pw, setPw] = useState("");
  const [confirmAcct, setConfirmAcct] = useState("");
  const wipe = useMutation({
    mutationFn: () => api.del("/data", { confirm: confirmData }),
    onSuccess: () => { qc.clear(); toast.success("All your data was deleted."); router.replace("/onboarding"); },
    onError: (e) => toast.error(errorText(e)),
  });
  const del = useMutation({
    mutationFn: () => api.del("/auth/account", { password: pw, confirm: confirmAcct }),
    onSuccess: () => { qc.clear(); router.replace("/"); },
    onError: (e) => toast.error(errorText(e)),
  });
  return (
    <Card>
      <SectionTitle hint="You own your data. Export it, or erase it, at any time.">Your data</SectionTitle>
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="max-w-xl text-[14.5px] text-steel">Download everything HireCheck holds about you as a JSON file. Passwords and connection secrets are never included.</p>
          <a href="/api/v1/data/export" className="inline-flex h-10 items-center gap-2 rounded-lg border border-line-strong bg-surface px-4 text-sm font-medium hover:bg-neutral-soft"><Download className="size-4" aria-hidden /> Export my data</a>
        </div>
        <div className="border-t border-line pt-5">
          <p className="font-medium">Delete all my data, keep my account</p>
          <p className="text-[13.5px] text-steel">Removes your profile, opportunities, resumes, emails, applications and uploaded files.</p>
          <div className="mt-2 flex flex-wrap gap-2"><Input className="max-w-48" placeholder='Type "DELETE"' value={confirmData} onChange={(e) => setConfirmData(e.target.value)} aria-label="Type DELETE to confirm" /><Button variant="danger" onClick={() => wipe.mutate()} loading={wipe.isPending} disabled={confirmData !== "DELETE"}>Delete my data</Button></div>
        </div>
        <div className="border-t border-line pt-5">
          <p className="font-medium">Delete my account</p>
          <p className="text-[13.5px] text-steel">Permanently removes your account and everything in it. This cannot be undone.</p>
          <div className="mt-2 flex flex-wrap gap-2"><Input className="max-w-48" type="password" placeholder="Your password" value={pw} onChange={(e) => setPw(e.target.value)} autoComplete="current-password" aria-label="Password" /><Input className="max-w-48" placeholder='Type "DELETE"' value={confirmAcct} onChange={(e) => setConfirmAcct(e.target.value)} aria-label="Type DELETE to confirm account deletion" /><Button variant="danger" onClick={() => del.mutate()} loading={del.isPending} disabled={confirmAcct !== "DELETE" || !pw}>Delete account</Button></div>
        </div>
      </div>
    </Card>
  );
}
