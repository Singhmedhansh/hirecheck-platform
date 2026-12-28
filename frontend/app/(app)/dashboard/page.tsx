"use client";

import { useQuery } from "@tanstack/react-query";
import { BadgeCheck, Briefcase, CalendarClock, Check, FileText, Mail, Search, ShieldCheck, Sparkles } from "lucide-react";
import Link from "next/link";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge, Card, EmptyState, ErrorState, LoadingBlock, Meter, PageHeader, SectionTitle } from "@/components/ui";
import { api } from "@/lib/api";
import { useApplications, useApprovals, useMe, useOpportunities, useProfile } from "@/lib/hooks";
import type { Application, ProviderStatus } from "@/lib/types";
import { fmtDate, pretty, normalizeVerdict, timeAgo, verdictTone } from "@/lib/utils";

const TILES = [
  { href: "/verify", title: "Verify opportunities", body: "Check a job or internship’s credibility.", Icon: ShieldCheck },
  { href: "/discover", title: "Discover jobs", body: "Find roles that fit your profile.", Icon: Search },
  { href: "/resume-studio", title: "Resume builder", body: "A truthful resume, personalised for each job.", Icon: FileText },
  { href: "/apply", title: "Apply by email", body: "Send a tailored application you approve.", Icon: Mail },
  { href: "/agent", title: "AI agent", body: "Give it a goal; it finds, checks and prepares.", Icon: Sparkles },
  { href: "/applications", title: "Application tracker", body: "Monitor applications and follow-ups.", Icon: Briefcase },
];

export default function Overview() {
  const me = useMe();
  const profile = useProfile();
  const opps = useOpportunities();
  const approvals = useApprovals("PENDING");
  const apps = useApplications();
  const reminders = useQuery({ queryKey: ["reminders"], queryFn: () => api.get<Application[]>("/applications/reminders?days=7") });
  const providers = useQuery({ queryKey: ["providers"], queryFn: () => api.get<ProviderStatus>("/providers/status"), staleTime: 60_000 });

  const first = (profile.data?.preferred_name || me.data?.name || "").split(" ")[0];
  const recent = (opps.data ?? []).filter((o) => o.latest).slice(0, 5);
  const byStatus = Object.entries((apps.data?.applications ?? []).reduce<Record<string, number>>((a, x) => ({ ...a, [x.status]: (a[x.status] ?? 0) + 1 }), {})).map(([status, count]) => ({ status: pretty(status), count }));

  const start = [
    { done: (profile.data?.completeness ?? 0) >= 80, href: "/profile", title: "Complete your profile" },
    { done: recent.length > 0, href: "/verify", title: "Check your first job" },
    { done: (apps.data?.applications ?? []).length > 0, href: "/agent", title: "Prepare an application" },
  ];
  const showStart = !!profile.data && !!opps.data && !!apps.data && start.some((s) => !s.done);

  return (
    <>
      <PageHeader title={`Welcome back${first ? `, ${first}` : ""}`} desc="Your personalised career workspace. Everything here uses your own profile and your own data." />

      {showStart && (
        <section aria-label="Get started" className="mb-6 rounded-xl border border-line bg-accent-soft p-5">
          <h2 className="text-[18px] font-semibold">Get started</h2>
          <ol className="mt-3 grid gap-2 sm:grid-cols-3">
            {start.map((s, i) => (
              <li key={s.title}>
                <Link href={s.href} className="flex min-h-11 items-center gap-3 rounded-lg bg-surface px-3 py-2.5 text-[14.5px] font-medium hover:underline">
                  <span className={`grid size-6 shrink-0 place-items-center rounded-full text-[12.5px] font-semibold ${s.done ? "bg-accent text-white" : "bg-neutral-soft"}`}>{s.done ? <Check className="size-3.5" aria-hidden /> : i + 1}</span>
                  {s.title}{s.done && <span className="sr-only"> (done)</span>}
                </Link>
              </li>
            ))}
          </ol>
        </section>
      )}

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {TILES.map(({ href, title, body, Icon }) => (
          <Link key={href} href={href} className="group rounded-xl border border-line bg-surface p-5 transition-colors hover:border-line-strong hover:bg-white">
            <Icon className="size-5 text-accent" aria-hidden />
            <p className="mt-3 font-semibold group-hover:underline">{title}</p>
            <p className="mt-0.5 text-[14px] text-steel">{body}</p>
          </Link>
        ))}
      </div>

      <div className="mt-6 grid gap-5 lg:grid-cols-[1.4fr_1fr]">
        <div className="space-y-5">
          <Card>
            <SectionTitle hint="Your last verification results, newest first.">Recent checks</SectionTitle>
            {opps.isPending ? <LoadingBlock rows={3} /> : opps.isError ? <ErrorState message="Recent checks could not be loaded." onRetry={() => opps.refetch()} /> : recent.length === 0 ? (
              <EmptyState title="Nothing checked yet" body="Paste a job message, add a link or upload a notice to see its evidence report." action={<Link href="/verify" className="inline-flex h-10 items-center rounded-lg bg-ink px-4 text-sm font-medium text-white">Verify an opportunity</Link>} icon={<ShieldCheck className="size-5" />} />
            ) : (
              <ul className="divide-y divide-line">
                {recent.map((o) => (
                  <li key={o.id} className="flex flex-wrap items-center justify-between gap-2 py-3 first:pt-0 last:pb-0">
                    <div className="min-w-0">
                      <Link href={`/verify?opportunity=${o.id}`} className="font-medium hover:underline">{o.role || "Untitled role"}</Link>
                      <p className="truncate text-[13.5px] text-steel">{o.company || "Unknown employer"} · {timeAgo(o.latest?.checked_at)}</p>
                    </div>
                    <Badge tone={verdictTone(o.latest?.verdict, o.latest?.risk_level)}>{normalizeVerdict(o.latest?.verdict)}</Badge>
                  </li>
                ))}
              </ul>
            )}
          </Card>

          <Card>
            <SectionTitle hint="Where each tracked application stands.">Application pipeline</SectionTitle>
            {apps.isPending ? <LoadingBlock rows={1} /> : byStatus.length === 0 ? (
              <EmptyState title="No applications tracked yet" body="Add an opportunity to the tracker from its verification report or the Discover page." icon={<Briefcase className="size-5" />} />
            ) : (
              <div className="h-[200px]" role="img" aria-label={"Applications by status: " + byStatus.map((b) => `${b.status} ${b.count}`).join(", ")}>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={byStatus} margin={{ left: -20, right: 8, top: 8 }}>
                    <CartesianGrid vertical={false} stroke="#e6ecf2" />
                    <XAxis dataKey="status" tick={{ fontSize: 11, fill: "#54657a" }} tickLine={false} axisLine={false} interval={0} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#54657a" }} tickLine={false} axisLine={false} />
                    <Tooltip cursor={{ fill: "#f0f4f8" }} />
                    <Bar dataKey="count" fill="#0f766e" radius={[4, 4, 0, 0]} maxBarSize={36} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </Card>
        </div>

        <div className="space-y-5">
          <Card>
            <SectionTitle>Profile completeness</SectionTitle>
            {profile.isPending ? <LoadingBlock rows={1} /> : profile.data ? (
              <>
                <p className="text-[32px] leading-none font-semibold">{profile.data.completeness ?? 0}%</p>
                <div className="mt-3"><Meter value={profile.data.completeness ?? 0} tone="good" label="Profile completeness" /></div>
                {(profile.data.missing ?? []).length > 0 && (
                  <>
                    <p className="mt-3 text-[13.5px] text-steel">Still missing: {(profile.data.missing ?? []).join(", ")}.</p>
                    <Link href="/profile" className="mt-2 inline-block text-[14px] font-medium text-blue underline underline-offset-2">Complete my profile</Link>
                  </>
                )}
              </>
            ) : null}
          </Card>

          <Card>
            <SectionTitle>Waiting for your approval</SectionTitle>
            {approvals.isPending ? <LoadingBlock rows={1} /> : (approvals.data ?? []).length === 0 ? (
              <p className="flex items-center gap-2 text-[14.5px] text-steel"><BadgeCheck className="size-4" aria-hidden /> Nothing is waiting. HireCheck never sends or submits without you.</p>
            ) : (
              <>
                <ul className="space-y-2 text-[14.5px]">{(approvals.data ?? []).slice(0, 3).map((a) => <li key={a.id}>{a.title}</li>)}</ul>
                <Link href="/approvals" className="mt-3 inline-block text-[14px] font-medium text-blue underline underline-offset-2">Review {(approvals.data ?? []).length} request(s)</Link>
              </>
            )}
          </Card>

          <Card>
            <SectionTitle>Follow-ups this week</SectionTitle>
            {reminders.isPending ? <LoadingBlock rows={1} /> : (reminders.data ?? []).length === 0 ? (
              <p className="flex items-center gap-2 text-[14.5px] text-steel"><CalendarClock className="size-4" aria-hidden /> No follow-ups due.</p>
            ) : (
              <ul className="space-y-2 text-[14.5px]">
                {(reminders.data ?? []).map((r) => (
                  <li key={r.id} className="flex items-center justify-between gap-2">
                    <span className="min-w-0 truncate">{r.role} · {r.company}</span>
                    <Badge tone={r.overdue ? "risk" : "warn"}>{r.overdue ? "Overdue" : fmtDate(r.followup_at)}</Badge>
                  </li>
                ))}
              </ul>
            )}
          </Card>

          <Card>
            <SectionTitle hint="What HireCheck can use right now.">Services</SectionTitle>
            {providers.isPending ? <LoadingBlock rows={1} /> : providers.data ? (
              <ul className="space-y-1.5 text-[14px]">
                <li className="flex justify-between"><span>AI writing and extraction</span><Badge tone={providers.data.llm.providers.some((p) => p.configured) ? "good" : "neutral"}>{providers.data.llm.providers.some((p) => p.configured) ? "Configured" : "Built-in rules"}</Badge></li>
                <li className="flex justify-between"><span>Web search</span><Badge tone={Object.values(providers.data.search.configured).some(Boolean) ? "good" : "neutral"}>{Object.values(providers.data.search.configured).some(Boolean) ? "Configured" : "Not configured"}</Badge></li>
                <li className="flex justify-between"><span>Email sending</span><Badge tone={providers.data.email.connections.length ? "good" : "neutral"}>{providers.data.email.connections.length ? "Connected" : "Draft only"}</Badge></li>
                <li className="flex justify-between"><span>Screenshot OCR</span><Badge tone={providers.data.ocr.available ? "good" : "neutral"}>{providers.data.ocr.available ? "Available" : "Not installed"}</Badge></li>
              </ul>
            ) : null}
            <Link href="/settings" className="mt-3 inline-block text-[13.5px] text-blue underline underline-offset-2">Open settings</Link>
          </Card>
        </div>
      </div>
    </>
  );
}
