"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, errorText } from "@/lib/api";
import type { Consents } from "@/lib/types";
import { useToast } from "./Providers";
import { Card, Checkbox, LoadingBlock, Notice, SectionTitle } from "./ui";

const CATS: { id: string; label: string; hint: string }[] = [
  { id: "resume", label: "Resume text", hint: "Sent to a cloud AI only when you upload a resume to be read." },
  { id: "profile", label: "Profile details", hint: "Sent only when you ask for AI wording of a resume, letter or email." },
];

export function ConsentPanel() {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["consents"], queryFn: () => api.get<Consents>("/consents") });
  const m = useMutation({
    mutationFn: (v: { category: string; granted: boolean }) => api.put("/consents", v),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["consents"] }); toast.success("Preference saved."); },
    onError: (e) => toast.error(errorText(e)),
  });
  if (q.isPending) return <LoadingBlock rows={1} />;
  const c = q.data;
  if (!c) return null;
  return (
    <Card>
      <SectionTitle hint={c.explanation}>Cloud AI and your personal data</SectionTitle>
      {!c.platform_allows_cloud_ai && <div className="mb-4"><Notice kind="info" title="Cloud AI is off for personal data">The operator of this installation has not enabled it, so your resume and profile are processed with built-in rules (or a local model) only. The choices below take effect only if it is enabled.</Notice></div>}
      <div className="space-y-3">
        {CATS.map((x) => (
          <Checkbox key={x.id} checked={!!c.categories[x.id]} onChange={(granted) => m.mutate({ category: x.id, granted })} label={<span><b>{x.label}</b><span className="block text-[13px] text-steel">{x.hint}</span></span>} />
        ))}
      </div>
      <p className="mt-4 text-[13px] text-steel">AI keys belong to the platform, not to you. You never need to bring your own.</p>
    </Card>
  );
}
