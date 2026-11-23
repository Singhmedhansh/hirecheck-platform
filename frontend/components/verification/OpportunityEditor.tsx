"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ShieldCheck } from "lucide-react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { api, errorText } from "@/lib/api";
import { keys } from "@/lib/hooks";
import type { Opportunity } from "@/lib/types";
import { csv } from "@/lib/utils";
import { useToast } from "../Providers";
import { Button, Card, Field, Input, Notice, Select, Textarea } from "../ui";

const schema = z.object({
  company: z.string().trim().max(200),
  role: z.string().trim().max(240),
  location: z.string().trim().max(200),
  employment_type: z.string(),
  work_mode: z.string(),
  salary_text: z.string().max(160),
  recruiter_email: z.string().trim().refine((v) => v === "" || z.string().email().safeParse(v).success, "Enter a valid email address or leave this blank."),
  company_domain: z.string().trim().max(253).refine((v) => v === "" || /^[a-z0-9.-]+\.[a-z]{2,}$/i.test(v.replace(/^https?:\/\//i, "").replace(/\/.*$/, "")), "Enter a website address such as example.com."),
  application_url: z.string().trim().max(1000).refine((v) => v === "" || /^https?:\/\//i.test(v), "Start the link with http:// or https://"),
  required_skills: z.string(),
  preferred_skills: z.string(),
});
type FormValues = z.infer<typeof schema>;

const SPAN_LABEL: Record<string, string> = { company_name: "employer", role_title: "role", recruiter_email: "recruiter email", application_url: "link", location: "location", salary_or_stipend: "pay", company_domain: "domain", payment_request: "payment request" };

/** Extraction is a proposal. The person confirms or corrects every field before any check runs. */
export function OpportunityEditor({ opp, onVerified }: { opp: Opportunity; onVerified: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const f = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: {
      company: opp.company, role: opp.role, location: opp.location, employment_type: opp.employment_type, work_mode: opp.work_mode, salary_text: opp.salary_text,
      recruiter_email: opp.recruiter_email, company_domain: opp.company_domain, application_url: opp.application_url,
      required_skills: opp.required_skills.join(", "), preferred_skills: opp.preferred_skills.join(", "),
    },
  });
  const run = useMutation({
    mutationFn: async (v: FormValues) => {
      await api.patch<Opportunity>(`/opportunities/${opp.id}`, { ...v, required_skills: csv(v.required_skills), preferred_skills: csv(v.preferred_skills) });
      return api.post(`/opportunities/${opp.id}/verify`);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: keys.opportunities });
      qc.invalidateQueries({ queryKey: ["verification", opp.id] });
      onVerified();
    },
    onError: (e) => toast.error(errorText(e)),
  });
  const spans = Object.entries(opp.extraction_spans ?? {}).filter(([k]) => SPAN_LABEL[k]);

  return (
    <Card>
      <h2 className="text-[19px] font-semibold">Check the details before verifying</h2>
      <p className="mt-1 text-[14.5px] text-steel">
        HireCheck read these from your {opp.source_type === "url" ? "link" : opp.source_type === "upload" ? "document" : "text"}. Anything it could not find is left blank, never guessed. Correct what is wrong; the checks use exactly what is below.
      </p>
      {opp.warnings.length > 0 && <div className="mt-3 space-y-2">{opp.warnings.map((w) => <Notice key={w} kind="warn">{w}</Notice>)}</div>}
      {spans.length > 0 && (
        <details className="mt-3 text-[13.5px] text-steel">
          <summary className="cursor-pointer font-medium text-ink">Where each value came from</summary>
          <ul className="mt-2 space-y-1">{spans.map(([k, v]) => <li key={k}><b>{SPAN_LABEL[k]}:</b> <span className="font-mono text-[12.5px]">“{v}”</span></li>)}</ul>
        </details>
      )}
      <form onSubmit={f.handleSubmit((v) => run.mutate(v))} noValidate className="mt-5 grid gap-4 sm:grid-cols-2">
        <Field label="Employer" error={f.formState.errors.company?.message}><Input {...f.register("company")} /></Field>
        <Field label="Role" error={f.formState.errors.role?.message}><Input {...f.register("role")} /></Field>
        <Field label="Location"><Input {...f.register("location")} /></Field>
        <Field label="Pay or stipend"><Input {...f.register("salary_text")} /></Field>
        <Field label="Job type">
          <Select {...f.register("employment_type")}>
            {["unknown", "internship", "full-time", "part-time", "contract", "freelance"].map((v) => <option key={v} value={v}>{v === "unknown" ? "Not stated" : v}</option>)}
          </Select>
        </Field>
        <Field label="Work mode">
          <Select {...f.register("work_mode")}>
            {["unknown", "remote", "hybrid", "onsite"].map((v) => <option key={v} value={v}>{v === "unknown" ? "Not stated" : v}</option>)}
          </Select>
        </Field>
        <Field label="Recruiter email" hint="As it appears in the message." error={f.formState.errors.recruiter_email?.message}><Input type="email" {...f.register("recruiter_email")} /></Field>
        <Field label="Employer website" hint="The employer’s own site, if you know it." error={f.formState.errors.company_domain?.message}><Input placeholder="example.com" {...f.register("company_domain")} /></Field>
        <Field label="Application link" className="sm:col-span-2" error={f.formState.errors.application_url?.message}><Input type="url" placeholder="https://" {...f.register("application_url")} /></Field>
        <Field label="Required skills (comma separated)" className="sm:col-span-2"><Input {...f.register("required_skills")} /></Field>
        <Field label="Preferred skills (comma separated)" className="sm:col-span-2"><Input {...f.register("preferred_skills")} /></Field>
        <Field label="Listing text" className="sm:col-span-2" hint="The original text stays as submitted and is what the risk rules read."><Textarea readOnly value={opp.description} className="min-h-28 bg-neutral-soft text-[13.5px]" /></Field>
        <div className="flex flex-wrap items-center gap-3 sm:col-span-2">
          <Button type="submit" loading={run.isPending}><ShieldCheck className="size-4" aria-hidden /> Verify opportunity</Button>
          {run.isPending && <span className="text-[13.5px] text-steel">Checking official sources. This can take up to a minute.</span>}
        </div>
      </form>
    </Card>
  );
}
