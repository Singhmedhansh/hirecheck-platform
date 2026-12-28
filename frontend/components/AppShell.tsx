"use client";

import { useQueryClient } from "@tanstack/react-query";
import { BadgeCheck, Briefcase, FileText, Gauge, LayoutDashboard, LogOut, Mail, Menu, Search, Send, Settings, ShieldCheck, Sparkles, UserRound, X } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { api } from "@/lib/api";
import { isSignedOut, useApprovals, useMe } from "@/lib/hooks";
import { cn } from "@/lib/utils";
import { FloatingControls } from "./FloatingControls";
import { Logo } from "./Logo";
import { ErrorState, Spinner } from "./ui";

const NAV = [
  { href: "/dashboard", label: "Overview", Icon: LayoutDashboard },
  { href: "/verify", label: "Verify opportunity", Icon: ShieldCheck },
  { href: "/discover", label: "Discover jobs", Icon: Search },
  { href: "/profile", label: "My profile", Icon: UserRound },
  { href: "/resume-studio", label: "Resume studio", Icon: FileText },
  { href: "/apply", label: "Apply by email", Icon: Send },
  { href: "/outreach", label: "Recruiter outreach", Icon: Mail },
  { href: "/agent", label: "Application agent", Icon: Sparkles },
  { href: "/approvals", label: "Approval queue", Icon: BadgeCheck },
  { href: "/applications", label: "Application tracker", Icon: Briefcase },
  { href: "/settings", label: "Settings", Icon: Settings },
];

export function AppShell({ children }: { children: ReactNode }) {
  const me = useMe();
  const router = useRouter();
  const path = usePathname();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);
  const [logoutFailed, setLogoutFailed] = useState(false);
  const pending = useApprovals("PENDING");
  const pendingCount = pending.data?.length ?? 0;

  useEffect(() => {
    if (me.isError && isSignedOut(me.error)) router.replace("/login");
    else if (me.data && !me.data.onboarding_completed_at && path !== "/onboarding") router.replace("/onboarding");
  }, [me.isError, me.error, me.data, path, router]);

  const signOut = async () => {
    setLoggingOut(true);
    setLogoutFailed(false);
    try {
      await api.post("/auth/logout");
    } catch (error) {
      if (!isSignedOut(error)) {
        setLogoutFailed(true);
        setLoggingOut(false);
        return;
      }
    }
    qc.clear();
    router.replace("/login");
  };

  if (me.isError && !isSignedOut(me.error)) {
    // The server did not answer (it may be waking up). The user is still signed in, so do not send them to the login page.
    return (
      <div className="grid min-h-dvh place-items-center px-4">
        <div className="w-full max-w-md">
          <ErrorState message="HireCheck could not reach its server. It may be starting up, which can take up to a minute. You are still signed in." onRetry={() => me.refetch()} />
        </div>
      </div>
    );
  }
  if (me.isPending || me.isError || !me.data || (!me.data.onboarding_completed_at && path !== "/onboarding")) {
    return (
      <div className="grid min-h-dvh place-items-center">
        <Spinner label={me.failureCount > 0 ? "Waking the server, this can take up to a minute" : "Opening your workspace"} />
      </div>
    );
  }
  const user = me.data;
  const logoutNotice = logoutFailed && (
    <p role="alert" className="fixed inset-x-4 top-16 z-40 rounded-xl border border-line bg-surface p-4 text-sm font-medium text-ink shadow-lg sm:left-auto sm:max-w-sm">
      Could not confirm logout. Please try again before leaving this device.
    </p>
  );
  if (path === "/onboarding") {
    // Onboarding gets minimal chrome: no navigation until the workspace is set up.
    return (
      <div className="min-h-dvh">
        <header className="glass-bar sticky top-0 z-30 flex h-14 items-center justify-between px-4 sm:px-8">
          <Logo href="/onboarding" />
          <button type="button" onClick={signOut} disabled={loggingOut} className="flex items-center gap-2 text-sm text-steel hover:text-ink">
            <LogOut className="size-4" aria-hidden /> {loggingOut ? "Logging out…" : "Log out"}
          </button>
        </header>
        <main className="mx-auto max-w-[72rem] px-4 pt-8 pb-28 sm:px-8">{children}</main>
        {logoutNotice}
      <FloatingControls />
      </div>
    );
  }
  const current = NAV.find((n) => path === n.href || path.startsWith(n.href + "/"));

  const renderNav = (onNavigate?: () => void) => (
    <nav aria-label="Main" className="space-y-0.5">
      {NAV.map(({ href, label, Icon }) => {
        const active = current?.href === href;
        return (
          <Link
            key={href}
            href={href}
            onClick={onNavigate}
            aria-current={active ? "page" : undefined}
            className={cn("flex items-center gap-3 rounded-lg px-3 py-2.5 text-[14.5px] transition-colors", active ? "bg-accent-soft font-medium text-accent-ink" : "text-steel hover:bg-neutral-soft hover:text-ink")}
          >
            <Icon className="size-[18px] shrink-0" aria-hidden />
            <span className="flex-1">{label}</span>
            {href === "/approvals" && pendingCount > 0 && <span className="grid min-w-5 place-items-center rounded-full bg-warn px-1.5 text-[11px] font-semibold text-white">{pendingCount}</span>}
          </Link>
        );
      })}
    </nav>
  );

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[16rem_minmax(0,1fr)]">
      <aside className="sticky top-0 hidden h-dvh flex-col justify-between border-r border-line bg-surface px-4 py-5 lg:flex">
        <div className="overflow-y-auto">
          <div className="px-2">
            <Logo href="/dashboard" />
          </div>
          <div className="mt-7">
            {renderNav()}
          </div>
        </div>
        <div className="border-t border-line pt-4">
          <p className="truncate px-2 text-sm font-medium">{user.name}</p>
          <p className="truncate px-2 text-[13px] text-steel">{user.email}</p>
          <button type="button" onClick={signOut} disabled={loggingOut} className="mt-3 flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-[14.5px] text-steel transition-colors hover:bg-neutral-soft hover:text-ink">
            <LogOut className="size-[18px]" aria-hidden /> {loggingOut ? "Logging out…" : "Log out"}
          </button>
        </div>
      </aside>

      <div className="min-w-0">
        <header className="glass-bar sticky top-0 z-30 flex h-14 items-center justify-between px-4 sm:px-6 lg:hidden">
          <Logo href="/dashboard" />
          <div className="flex items-center gap-2">
            {pendingCount > 0 && (
              <Link href="/approvals" className="rounded-full bg-warn-soft px-2.5 py-1 text-[12px] font-semibold text-warn">
                {pendingCount} to approve
              </Link>
            )}
            <button aria-label={open ? "Close menu" : "Open menu"} aria-expanded={open} onClick={() => setOpen((o) => !o)} className="grid size-9 place-items-center rounded-lg border border-line-strong bg-surface">
              {open ? <X className="size-5" /> : <Menu className="size-5" />}
            </button>
          </div>
        </header>
        {open && (
          <div className="fixed inset-x-0 top-14 bottom-0 z-20 overflow-y-auto bg-surface px-4 pt-3 pb-24 lg:hidden">
            {renderNav(() => setOpen(false))}
            <div className="mt-4 border-t border-line pt-4">
              <p className="truncate text-sm font-medium">{user.name}</p>
              <p className="truncate text-[13px] text-steel">{user.email}</p>
              <button type="button" onClick={signOut} disabled={loggingOut} className="mt-3 flex items-center gap-3 rounded-lg px-1 py-2 text-[14.5px] text-steel">
                <LogOut className="size-[18px]" aria-hidden /> {loggingOut ? "Logging out…" : "Log out"}
              </button>
            </div>
          </div>
        )}
        <main id="main" className="mx-auto max-w-[72rem] px-4 pt-6 pb-28 sm:px-6 lg:px-10 lg:pt-10 lg:pb-24">
          <p className="mb-4 hidden items-center gap-1.5 text-[13px] text-steel lg:flex">
            <Gauge className="size-3.5" aria-hidden /> {current?.label ?? "Workspace"}
          </p>
          {children}
        </main>
      </div>
      {logoutNotice}
        <FloatingControls />
    </div>
  );
}
