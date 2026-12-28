"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Mail } from "lucide-react";
import { useState } from "react";
import { api, errorText } from "@/lib/api";
import type { Connections } from "@/lib/types";
import { useToast } from "./Providers";
import { Badge, Button, Card, Field, Input, LoadingBlock, Notice, SectionTitle } from "./ui";

/** Gmail via the user's own Google OAuth (never a password), SMTP with an app password, or a mailto draft. */
export function EmailConnect() {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["email-connections"], queryFn: () => api.get<Connections>("/outreach/connections") });
  const [smtp, setSmtp] = useState({ host: "", port: 587, username: "", app_password: "", from_name: "" });
  const [showSmtp, setShowSmtp] = useState(false);
  const refresh = () => qc.invalidateQueries({ queryKey: ["email-connections"] });

  const gmail = useMutation({
    mutationFn: () => api.get<{ url: string }>("/outreach/google/start"),
    onSuccess: (r) => { window.location.href = r.url; },
    onError: (e) => toast.error(errorText(e)),
  });
  const save = useMutation({
    mutationFn: () => api.put("/outreach/connections/smtp", { ...smtp, use_tls: true }),
    onSuccess: () => { toast.success("SMTP saved."); setSmtp((s) => ({ ...s, app_password: "" })); setShowSmtp(false); refresh(); },
    onError: (e) => toast.error(errorText(e)),
  });
  const test = useMutation({
    mutationFn: () => api.post<{ ok: boolean; message: string }>("/outreach/connections/smtp/test"),
    onSuccess: (r) => (r.ok ? toast.success(r.message) : toast.error(r.message)),
    onError: (e) => toast.error(errorText(e)),
  });
  const disconnect = useMutation({
    mutationFn: (p: string) => api.del(`/outreach/connections/${p}`),
    onSuccess: () => { toast.success("Disconnected and credentials deleted."); refresh(); },
    onError: (e) => toast.error(errorText(e)),
  });

  if (q.isPending) return <LoadingBlock rows={2} />;
  const c = q.data;
  const has = (p: string) => c?.connections.find((x) => x.provider === p);

  return (
    <Card>
      <SectionTitle hint="Connect only if you want HireCheck to send recruiter emails for you. Every email still needs your approval.">Email sending</SectionTitle>
      <div className="space-y-4">
        {c?.platform_sender && <Notice kind="success">HireCheck can send for this account. Approved emails go out in your name through HireCheck, and replies come to you. Connect your own mailbox below to send from your own address instead.</Notice>}
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-line p-4">
          <div className="min-w-0">
            <p className="flex items-center gap-2 font-medium"><Mail className="size-4" aria-hidden /> Gmail {has("gmail") && <Badge tone="good">Connected</Badge>}</p>
            <p className="mt-1 text-[13.5px] text-steel">{has("gmail") ? `Sending as ${has("gmail")?.account || "your Gmail account"}.` : "Sign in with Google. HireCheck asks only for permission to send, and never sees your password."}</p>
          </div>
          {has("gmail") ? (
            <Button variant="secondary" size="sm" onClick={() => disconnect.mutate("gmail")} loading={disconnect.isPending}>Disconnect</Button>
          ) : (
            <Button size="sm" onClick={() => gmail.mutate()} loading={gmail.isPending} disabled={!c?.gmail_available}>Connect Gmail</Button>
          )}
        </div>
        {!c?.gmail_available && !has("gmail") && <Notice kind="info">Gmail sign-in has not been set up on this server yet. Use SMTP below, or open drafts in your own email app.</Notice>}

        <div className="rounded-lg border border-line p-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="font-medium">SMTP with an app password {has("smtp") && <Badge tone="good">Saved</Badge>}</p>
              <p className="mt-1 text-[13.5px] text-steel">Use an app password from your email provider. Never your normal password.</p>
            </div>
            <div className="flex gap-2">
              {has("smtp") && <Button variant="secondary" size="sm" onClick={() => test.mutate()} loading={test.isPending}>Test sign-in</Button>}
              {has("smtp") ? <Button variant="ghost" size="sm" onClick={() => disconnect.mutate("smtp")}>Remove</Button> : <Button variant="secondary" size="sm" onClick={() => setShowSmtp((s) => !s)}>{showSmtp ? "Close" : "Set up"}</Button>}
            </div>
          </div>
          {showSmtp && (
            <form className="mt-4 grid gap-3 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
              <Field label="SMTP host"><Input value={smtp.host} onChange={(e) => setSmtp({ ...smtp, host: e.target.value })} placeholder="smtp.example.com" required /></Field>
              <Field label="Port"><Input type="number" value={smtp.port} onChange={(e) => setSmtp({ ...smtp, port: Number(e.target.value) })} /></Field>
              <Field label="Username"><Input value={smtp.username} onChange={(e) => setSmtp({ ...smtp, username: e.target.value })} autoComplete="off" required /></Field>
              <Field label="App password"><Input type="password" value={smtp.app_password} onChange={(e) => setSmtp({ ...smtp, app_password: e.target.value })} autoComplete="off" required /></Field>
              <Field label="Sender name (optional)" className="sm:col-span-2"><Input value={smtp.from_name} onChange={(e) => setSmtp({ ...smtp, from_name: e.target.value })} /></Field>
              <div className="sm:col-span-2"><Button type="submit" loading={save.isPending}>Save SMTP settings</Button></div>
            </form>
          )}
        </div>
        <p className="text-[13px] text-steel">Without a connected account, “Open in my email app” prepares a draft that is clearly marked <b>not sent</b>. Sending is limited to {c?.daily_limit} emails a day to protect your mailbox.</p>
      </div>
    </Card>
  );
}
