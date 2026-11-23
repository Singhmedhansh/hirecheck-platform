"use client";

import { FileUp } from "lucide-react";
import { useRef, useState } from "react";
import { api, errorText } from "@/lib/api";
import type { ImportDraft, Profile } from "@/lib/types";
import { useToast } from "../Providers";
import { Button, Notice } from "../ui";

export type ImportResult = { draftId: string; profile: Profile; warnings: string[]; method: string; reason: string };

/** Upload a PDF or DOCX. The parsed result is a DRAFT for the user to review; it never changes the profile by itself. */
export function ResumeImport({ onImported }: { onImported: (r: ImportResult) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [summary, setSummary] = useState<ImportResult | null>(null);
  const toast = useToast();

  async function pick(file: File) {
    setErr("");
    setBusy(true);
    try {
      const draft = await api.upload<ImportDraft>("/profile/import-resume", file);
      const merged = await api.get<ImportDraft>(`/profile/import-drafts/${draft.id}?merged=true`);
      const result = { draftId: draft.id, profile: merged.extracted, warnings: draft.warnings, method: draft.method, reason: draft.degraded_reason };
      setSummary(result);
      onImported(result);
      toast.success("Resume read. Review what was found before saving.");
    } catch (e) {
      setErr(errorText(e));
    } finally {
      setBusy(false);
      if (input.current) input.current.value = "";
    }
  }

  const ex = summary?.profile;
  return (
    <div className="space-y-3">
      <div className="rounded-xl border border-dashed border-line-strong bg-surface p-6 text-center">
        <div className="mx-auto mb-3 grid size-11 place-items-center rounded-full bg-accent-soft text-accent"><FileUp className="size-5" /></div>
        <p className="font-medium">Upload your resume (PDF or DOCX)</p>
        <p className="mx-auto mt-1 max-w-md text-[13.5px] text-steel">HireCheck reads the text on this server and proposes your profile. Nothing is saved until you review and confirm it. Scanned PDFs without selectable text cannot be read.</p>
        <input ref={input} type="file" accept=".pdf,.docx" className="sr-only" id="resume-file" onChange={(e) => e.target.files?.[0] && pick(e.target.files[0])} />
        <Button type="button" className="mt-4" loading={busy} onClick={() => input.current?.click()}>Choose a file</Button>
      </div>
      {err && <Notice kind="error" title="That file could not be used">{err}</Notice>}
      {ex && (
        <Notice kind="success" title="Here is what was found">
          {ex.educations.length} education, {ex.experiences.length} experience, {ex.projects.length} project and {ex.skills.length} skill entries. Items from the resume are marked <b>Needs your confirmation</b>: tick “Confirmed” on the ones that are right and fix or remove the rest.
          {summary.method !== "deterministic" && <> Wording was assisted by {summary.method.split("+")[1]}.</>}
          {summary.warnings.length > 0 && <ul className="mt-2 list-disc pl-5 text-[13.5px]">{summary.warnings.map((w) => <li key={w}>{w}</li>)}</ul>}
        </Notice>
      )}
    </div>
  );
}
