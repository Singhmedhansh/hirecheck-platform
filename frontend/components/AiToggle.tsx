"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, errorText } from "@/lib/api";
import type { Consents } from "@/lib/types";
import { useToast } from "./Providers";
import { Checkbox } from "./ui";

/** Turns AI wording on. Profile details leave this server only with the user's consent, so ticking it asks for and records that consent. */
export function AiToggle({ checked, onChange, what }: { checked: boolean; onChange: (v: boolean) => void; what: string }) {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["consents"], queryFn: () => api.get<Consents>("/consents") });
  const grant = useMutation({
    mutationFn: () => api.put("/consents", { category: "profile", granted: true }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["consents"] }); onChange(true); },
    onError: (e) => toast.error(errorText(e)),
  });
  const available = !!q.data?.platform_allows_cloud_ai;
  return (
    <Checkbox
      checked={checked && available}
      disabled={!available || grant.isPending}
      onChange={(v) => { if (v && !q.data?.categories.profile) grant.mutate(); else onChange(v); }}
      label={<span><b>{what}</b><span className="block text-[13px] text-steel">{available ? "Ticking this lets HireCheck send your profile details to its AI provider (Groq or Google Gemini). Any claim that is not in your profile is rejected. You can withdraw this in Settings." : q.isPending ? "Checking whether AI is available." : "AI writing is not enabled on this server, so built-in templates are used."}</span></span>}
    />
  );
}
