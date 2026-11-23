"use client";

import { useQueryClient } from "@tanstack/react-query";
import { Check } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { AppShell } from "@/components/AppShell";
import { ConsentPanel } from "@/components/ConsentPanel";
import { EmailConnect } from "@/components/EmailConnect";
import { AchievementsSection, EducationSection, emptyProfile, ExperienceSection, PersonalSection, PreferencesSection, ProjectsSection, SkillsSection } from "@/components/profile/Sections";
import { ResumeImport } from "@/components/profile/ResumeImport";
import { useToast } from "@/components/Providers";
import { Button, Card, ErrorState, LoadingBlock, Notice } from "@/components/ui";
import { api, errorText } from "@/lib/api";
import { keys, useMe, useProfile } from "@/lib/hooks";
import type { Profile } from "@/lib/types";
import { cn } from "@/lib/utils";

const STEPS = ["Account", "Personal profile", "Skills and experience", "Resume upload", "Job preferences", "Email (optional)", "Review and finish"];

export default function OnboardingPage() {
  const profile = useProfile();
  const me = useMe();
  if (profile.isPending || me.isPending) {
    return <AppShell><div className="mx-auto max-w-3xl"><LoadingBlock rows={4} /></div></AppShell>;
  }
  if (profile.isError || !profile.data) return <AppShell><div className="mx-auto max-w-3xl"><ErrorState message="Your profile could not be loaded." onRetry={() => profile.refetch()} /></div></AppShell>;
  return (
    <AppShell>
      <Wizard initial={profile.data} startStep={Math.min(Math.max(me.data?.onboarding_step ?? 2, 2), 6)} />
    </AppShell>
  );
}

function Wizard({ initial, startStep }: { initial: Profile; startStep: number }) {
  const [step, setStep] = useState(startStep);
  const [p, setP] = useState<Profile>({ ...emptyProfile(), ...initial });
  const [draftId, setDraftId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const router = useRouter();
  const qc = useQueryClient();
  const toast = useToast();

  async function persist() {
    const saved = draftId ? await api.post<Profile>(`/profile/import-drafts/${draftId}/apply`, p) : await api.put<Profile>("/profile", p);
    if (draftId) setDraftId(null);
    setP({ ...emptyProfile(), ...saved });
    qc.setQueryData(keys.profile, saved);
    return saved;
  }

  async function go(next: number, save = true) {
    setErr("");
    setBusy(true);
    try {
      if (save && step >= 2 && step <= 5) await persist();
      await api.patch("/onboarding", { step: Math.min(next, 7) }).catch(() => null);
      setStep(next);
      window.scrollTo({ top: 0 });
    } catch (e) {
      setErr(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  async function finish() {
    setErr("");
    setBusy(true);
    try {
      await persist();
      await api.post("/onboarding/complete");
      await qc.invalidateQueries({ queryKey: keys.me });
      toast.success("Your workspace is ready.");
      router.replace("/dashboard");
    } catch (e) {
      setErr(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  const unconfirmed = [...p.educations, ...p.experiences, ...p.skills, ...p.projects, ...p.achievements].filter((x) => !x.confirmed).length;

  return (
    <div className="mx-auto max-w-3xl">
      <h1 className="text-[28px] font-semibold">Set up your workspace</h1>
      <p className="mt-1 text-steel">A few minutes now means every check, resume and email uses your real details. You can change anything later.</p>

      <ol className="my-6 flex gap-1.5 overflow-x-auto pb-1" aria-label="Progress">
        {STEPS.map((label, i) => {
          const n = i + 1;
          const state = n < step ? "done" : n === step ? "current" : "todo";
          return (
            <li key={label} aria-current={state === "current" ? "step" : undefined} className={cn("flex shrink-0 items-center gap-2 rounded-full border px-3 py-1.5 text-[13px]", state === "current" ? "border-accent bg-accent-soft font-medium text-accent-ink" : state === "done" ? "border-line bg-surface text-steel" : "border-line text-steel/70")}>
              <span className={cn("grid size-5 place-items-center rounded-full text-[11px]", state === "done" ? "bg-accent text-white" : "bg-neutral-soft")}>{state === "done" ? <Check className="size-3" /> : n}</span>
              {label}
            </li>
          );
        })}
      </ol>

      <div className="space-y-5">
        {err && <Notice kind="error">{err}</Notice>}

        {step === 2 && (
          <>
            <Notice kind="info" title="Have a resume?">
              You can skip ahead and let HireCheck read it, then come back and review.{" "}
              <button type="button" onClick={() => go(4, false)} className="font-medium text-blue underline underline-offset-2">Go to resume upload</button>
            </Notice>
            <PersonalSection p={p} set={setP} />
            <EducationSection p={p} set={setP} />
          </>
        )}
        {step === 3 && (
          <>
            <SkillsSection p={p} set={setP} />
            <ExperienceSection p={p} set={setP} />
            <ProjectsSection p={p} set={setP} />
            <AchievementsSection p={p} set={setP} />
          </>
        )}
        {step === 4 && (
          <>
            <ResumeImport onImported={(r) => { setP({ ...emptyProfile(), ...r.profile }); setDraftId(r.draftId); }} />
            {unconfirmed > 0 && <Notice kind="warn" title={`${unconfirmed} item(s) need your confirmation`}>Open the previous step to tick “Confirmed” on what is correct. Unconfirmed items are never used in anything HireCheck writes.</Notice>}
            <p className="text-[13.5px] text-steel">No resume? Skip this step. Everything you entered by hand is already saved.</p>
          </>
        )}
        {step === 5 && <PreferencesSection p={p} set={setP} />}
        {step === 6 && (
          <>
            <EmailConnect />
            <p className="text-[13.5px] text-steel">Optional. You can connect or change this later in Settings.</p>
          </>
        )}
        {step === 7 && (
          <>
            <Card>
              <h2 className="text-[18px] font-semibold">Review</h2>
              <dl className="mt-3 grid gap-x-6 gap-y-2 text-[14.5px] sm:grid-cols-2">
                <div><dt className="text-steel">Name</dt><dd className="font-medium">{p.full_name || "—"}</dd></div>
                <div><dt className="text-steel">Email</dt><dd className="font-medium">{p.email || "—"}</dd></div>
                <div><dt className="text-steel">Education</dt><dd className="font-medium">{p.educations.length} entr{p.educations.length === 1 ? "y" : "ies"}</dd></div>
                <div><dt className="text-steel">Skills</dt><dd className="font-medium">{p.skills.filter((s) => s.confirmed).length} confirmed{p.skills.some((s) => !s.confirmed) ? `, ${p.skills.filter((s) => !s.confirmed).length} to confirm` : ""}</dd></div>
                <div><dt className="text-steel">Projects and experience</dt><dd className="font-medium">{p.projects.length} project(s), {p.experiences.length} experience(s)</dd></div>
                <div><dt className="text-steel">Target roles</dt><dd className="font-medium">{p.target_roles.join(", ") || "—"}</dd></div>
              </dl>
              {!p.full_name && <div className="mt-4"><Notice kind="warn">Add your name in step 2 before finishing.</Notice></div>}
              {unconfirmed > 0 && <div className="mt-4"><Notice kind="warn">{unconfirmed} imported item(s) are still unconfirmed. You can finish now and confirm them later from My profile.</Notice></div>}
            </Card>
            <ConsentPanel />
          </>
        )}

        <div className="flex items-center justify-between gap-3 pt-2">
          {step > 2 ? <Button variant="secondary" onClick={() => go(step - 1, step <= 5)} disabled={busy}>Back</Button> : <span />}
          {step < 7 ? (
            <Button onClick={() => go(step + 1, step <= 5)} loading={busy}>{step === 6 ? "Continue without connecting" : step === 4 ? "Save and continue" : "Save and continue"}</Button>
          ) : (
            <Button onClick={finish} loading={busy} disabled={!p.full_name.trim()}>Finish and open my workspace</Button>
          )}
        </div>
      </div>
    </div>
  );
}
