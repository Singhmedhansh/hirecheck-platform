"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { AchievementsSection, EducationSection, emptyProfile, ExperienceSection, PersonalSection, PreferencesSection, ProjectsSection, SkillsSection } from "@/components/profile/Sections";
import { ResumeImport } from "@/components/profile/ResumeImport";
import { PageGuide } from "@/components/PageGuide";
import { useToast } from "@/components/Providers";
import { Button, Card, ErrorState, LoadingBlock, Meter, Notice, PageHeader, Tabs } from "@/components/ui";
import { api, errorText } from "@/lib/api";
import { keys, useProfile } from "@/lib/hooks";
import type { Profile } from "@/lib/types";

type Tab = "personal" | "experience" | "skills" | "preferences" | "import";

export default function ProfilePage() {
  const q = useProfile();
  if (q.isPending) return <><PageHeader title="My profile" /><LoadingBlock rows={4} /></>;
  if (q.isError || !q.data) return <ErrorState message={errorText(q.error)} onRetry={() => q.refetch()} />;
  return <Editor initial={q.data} />;
}

function Editor({ initial }: { initial: Profile }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [p, setP] = useState<Profile>({ ...emptyProfile(), ...initial });
  const [draftId, setDraftId] = useState<string | null>(null);
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState("");
  const [tab, setTab] = useState<Tab>("personal");
  const set = (n: Profile) => { setP(n); setDirty(true); };
  const unconfirmed = [...p.educations, ...p.experiences, ...p.skills, ...p.projects, ...p.achievements].filter((x) => !x.confirmed).length;

  async function save() {
    setErr("");
    setSaving(true);
    try {
      const saved = draftId ? await api.post<Profile>(`/profile/import-drafts/${draftId}/apply`, p) : await api.put<Profile>("/profile", p);
      setDraftId(null);
      setP({ ...emptyProfile(), ...saved });
      qc.setQueryData(keys.profile, saved);
      setDirty(false);
      toast.success("Profile saved.");
    } catch (e) {
      setErr(errorText(e));
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <PageHeader title="My profile" desc="The single source of truth for every resume, letter, email and match. Only items you have confirmed are ever used." />
      <PageGuide id="profile" />
      <Card className="mb-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="min-w-[14rem] flex-1">
            <p className="flex justify-between text-[14px]"><b>Profile completeness</b><span>{initial.completeness ?? 0}%</span></p>
            <div className="mt-2"><Meter value={initial.completeness ?? 0} label="Profile completeness" /></div>
            {(initial.missing ?? []).length > 0 && <p className="mt-2 text-[13px] text-steel">Missing: {(initial.missing ?? []).join(", ")}.</p>}
          </div>
        </div>
      </Card>
      {unconfirmed > 0 && <div className="mb-5"><Notice kind="warn" title={`${unconfirmed} item(s) are not confirmed yet`}>Unconfirmed items are ignored by resumes, emails and the agent. Tick “Confirmed” on the ones that are correct.</Notice></div>}
      {draftId && <div className="mb-5"><Notice kind="info" title="You are reviewing an imported resume">Nothing is saved until you press “Save profile”. Remove or fix anything wrong first.</Notice></div>}
      {err && <div className="mb-5"><Notice kind="error">{err}</Notice></div>}

      <Tabs<Tab>
        value={tab}
        onChange={setTab}
        tabs={[{ id: "personal", label: "Personal and education" }, { id: "experience", label: "Experience and projects" }, { id: "skills", label: "Skills and achievements" }, { id: "preferences", label: "Job preferences" }, { id: "import", label: "Import a resume" }]}
      />
      <div className="mt-5 space-y-5">
        {tab === "personal" && <><PersonalSection p={p} set={set} /><EducationSection p={p} set={set} /></>}
        {tab === "experience" && <><ExperienceSection p={p} set={set} /><ProjectsSection p={p} set={set} /></>}
        {tab === "skills" && <><SkillsSection p={p} set={set} /><AchievementsSection p={p} set={set} /></>}
        {tab === "preferences" && <PreferencesSection p={p} set={set} />}
        {tab === "import" && <ResumeImport onImported={(r) => { setP({ ...emptyProfile(), ...r.profile }); setDraftId(r.draftId); setDirty(true); setTab("skills"); }} />}
      </div>

      <div className="sticky bottom-0 z-20 -mx-4 mt-8 border-t border-line bg-paper/95 py-3 pr-4 pl-18 backdrop-blur sm:-mx-6 sm:pr-6 sm:pl-20 lg:-mx-10 lg:pr-10 lg:pl-20">
        <div className="flex items-center justify-between gap-3">
          <p className="text-[13.5px] text-steel">{dirty ? "You have unsaved changes." : "All changes saved."}</p>
          <Button onClick={save} loading={saving} disabled={!dirty}>Save profile</Button>
        </div>
      </div>
    </>
  );
}
