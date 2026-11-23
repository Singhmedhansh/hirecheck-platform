"use client";

import { Plus, Trash2 } from "lucide-react";
import type { ReactNode } from "react";
import type { Achievement, Education, Experience, Profile, Project, Skill } from "@/lib/types";
import { Badge, Button, Card, Checkbox, Field, Input, ListInput, SectionTitle, Select, Textarea } from "../ui";

type Props = { p: Profile; set: (next: Profile) => void };

const JOB_TYPES = ["internship", "full-time", "part-time", "contract", "freelance"];
const WORK_MODES = ["remote", "hybrid", "onsite"];

export function ProvenanceBadge({ provenance, confirmed }: { provenance: string; confirmed: boolean }) {
  if (!confirmed) return <Badge tone="warn" title="Imported but not yet confirmed. Unconfirmed items are never used in resumes or emails.">Needs your confirmation</Badge>;
  if (provenance === "resume_extracted") return <Badge tone="blue">From resume, confirmed</Badge>;
  if (provenance === "ai_suggested_unconfirmed") return <Badge tone="warn">AI suggestion</Badge>;
  return null;
}

function ItemCard({ title, fact, onChange, onRemove, children }: { title: string; fact: { provenance: string; confirmed: boolean }; onChange: (confirmed: boolean) => void; onRemove: () => void; children: ReactNode }) {
  return (
    <div className={`rounded-lg border p-4 ${fact.confirmed ? "border-line" : "border-warn/40 bg-warn-soft/30"}`}>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-2">
          <p className="truncate text-[14.5px] font-medium">{title || "New entry"}</p>
          <ProvenanceBadge provenance={fact.provenance} confirmed={fact.confirmed} />
        </div>
        <div className="flex items-center gap-3">
          <Checkbox checked={fact.confirmed} onChange={onChange} label={<span className="text-[13px]">Confirmed</span>} />
          <button type="button" aria-label="Remove entry" onClick={onRemove} className="text-steel hover:text-risk">
            <Trash2 className="size-4" />
          </button>
        </div>
      </div>
      {children}
    </div>
  );
}

const upd = <T,>(list: T[], i: number, patch: Partial<T>): T[] => list.map((x, j) => (j === i ? { ...x, ...patch } : x));
const without = <T,>(list: T[], i: number): T[] => list.filter((_, j) => j !== i);
const fresh = { provenance: "user_entered", confirmed: true };

export function PersonalSection({ p, set }: Props) {
  const f = (k: keyof Profile) => ({ value: (p[k] as string) ?? "", onChange: (e: { target: { value: string } }) => set({ ...p, [k]: e.target.value }) });
  return (
    <Card>
      <SectionTitle hint="This is the only place your contact details come from when a resume or email is written.">Personal details</SectionTitle>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Full name"><Input {...f("full_name")} autoComplete="name" /></Field>
        <Field label="Preferred name (optional)"><Input {...f("preferred_name")} /></Field>
        <Field label="Contact email"><Input type="email" {...f("email")} autoComplete="email" /></Field>
        <Field label="Phone (optional)"><Input {...f("phone")} autoComplete="tel" /></Field>
        <Field label="City"><Input {...f("city")} /></Field>
        <Field label="Country"><Input {...f("country")} /></Field>
        <Field label="Headline" hint="For example: Final-year computer science student" className="sm:col-span-2"><Input {...f("headline")} /></Field>
        <Field label="Summary (optional)" hint="Only what you write here appears as a summary on your resume." className="sm:col-span-2"><Textarea {...f("summary")} /></Field>
        <Field label="LinkedIn"><Input type="url" placeholder="https://" {...f("linkedin_url")} /></Field>
        <Field label="GitHub"><Input type="url" placeholder="https://" {...f("github_url")} /></Field>
        <Field label="Portfolio or website" className="sm:col-span-2"><Input type="url" placeholder="https://" {...f("portfolio_url")} /></Field>
      </div>
    </Card>
  );
}

export function EducationSection({ p, set }: Props) {
  const add = () => set({ ...p, educations: [...p.educations, { ...fresh, institution: "", degree: "", field_of_study: "", start_year: null, end_year: null, status: "studying", grade: "" } as Education] });
  return (
    <Card>
      <SectionTitle hint="College, degree and graduation year.">Education</SectionTitle>
      <div className="space-y-3">
        {p.educations.map((e, i) => {
          const patch = (x: Partial<Education>) => set({ ...p, educations: upd(p.educations, i, x) });
          return (
            <ItemCard key={e.id ?? `n${i}`} title={e.institution} fact={e} onChange={(confirmed) => patch({ confirmed })} onRemove={() => set({ ...p, educations: without(p.educations, i) })}>
              <div className="grid gap-3 sm:grid-cols-2">
                <Field label="Institution"><Input value={e.institution} onChange={(ev) => patch({ institution: ev.target.value })} /></Field>
                <Field label="Degree"><Input value={e.degree} placeholder="B.E., B.Tech, M.Sc…" onChange={(ev) => patch({ degree: ev.target.value })} /></Field>
                <Field label="Field of study"><Input value={e.field_of_study} onChange={(ev) => patch({ field_of_study: ev.target.value })} /></Field>
                <Field label="Status">
                  <Select value={e.status} onChange={(ev) => patch({ status: ev.target.value })}>
                    <option value="studying">Studying</option>
                    <option value="graduated">Graduated</option>
                  </Select>
                </Field>
                <Field label="Start year"><Input type="number" value={e.start_year ?? ""} onChange={(ev) => patch({ start_year: ev.target.value ? Number(ev.target.value) : null })} /></Field>
                <Field label="Graduation year"><Input type="number" value={e.end_year ?? ""} onChange={(ev) => patch({ end_year: ev.target.value ? Number(ev.target.value) : null })} /></Field>
                <Field label="Grade or CGPA (optional)"><Input value={e.grade} onChange={(ev) => patch({ grade: ev.target.value })} /></Field>
              </div>
            </ItemCard>
          );
        })}
      </div>
      <Button type="button" variant="secondary" size="sm" className="mt-3" onClick={add}><Plus className="size-4" /> Add education</Button>
    </Card>
  );
}

export function ExperienceSection({ p, set }: Props) {
  const add = () => set({ ...p, experiences: [...p.experiences, { ...fresh, organisation: "", role: "", kind: "internship", start_date: null, end_date: null, current: false, description: "", bullets: [] } as Experience] });
  return (
    <Card>
      <SectionTitle hint="Internships, jobs, volunteering and freelance work. Bullets are used word for word unless you choose AI wording and approve it.">Experience</SectionTitle>
      <div className="space-y-3">
        {p.experiences.map((e, i) => {
          const patch = (x: Partial<Experience>) => set({ ...p, experiences: upd(p.experiences, i, x) });
          return (
            <ItemCard key={e.id ?? `n${i}`} title={[e.role, e.organisation].filter(Boolean).join(" at ")} fact={e} onChange={(confirmed) => patch({ confirmed })} onRemove={() => set({ ...p, experiences: without(p.experiences, i) })}>
              <div className="grid gap-3 sm:grid-cols-2">
                <Field label="Role"><Input value={e.role} onChange={(ev) => patch({ role: ev.target.value })} /></Field>
                <Field label="Organisation"><Input value={e.organisation} onChange={(ev) => patch({ organisation: ev.target.value })} /></Field>
                <Field label="Start date"><Input type="date" value={e.start_date ?? ""} onChange={(ev) => patch({ start_date: ev.target.value || null })} /></Field>
                <Field label="End date"><Input type="date" value={e.end_date ?? ""} disabled={e.current} onChange={(ev) => patch({ end_date: ev.target.value || null })} /></Field>
                <div className="sm:col-span-2"><Checkbox checked={e.current} onChange={(current) => patch({ current, end_date: current ? null : e.end_date })} label="I currently work here" /></div>
                <Field label="What you did (one point per line)" className="sm:col-span-2">
                  <Textarea value={e.bullets.join("\n")} onChange={(ev) => patch({ bullets: ev.target.value.split("\n").filter((l) => l.trim() !== "") })} />
                </Field>
              </div>
            </ItemCard>
          );
        })}
      </div>
      <Button type="button" variant="secondary" size="sm" className="mt-3" onClick={add}><Plus className="size-4" /> Add experience</Button>
    </Card>
  );
}

export function ProjectsSection({ p, set }: Props) {
  const add = () => set({ ...p, projects: [...p.projects, { ...fresh, name: "", description: "", technologies: [], contribution: "", url: "", bullets: [] } as Project] });
  return (
    <Card>
      <SectionTitle hint="Projects are strong evidence of skills. List what you built and what you used.">Projects</SectionTitle>
      <div className="space-y-3">
        {p.projects.map((e, i) => {
          const patch = (x: Partial<Project>) => set({ ...p, projects: upd(p.projects, i, x) });
          return (
            <ItemCard key={e.id ?? `n${i}`} title={e.name} fact={e} onChange={(confirmed) => patch({ confirmed })} onRemove={() => set({ ...p, projects: without(p.projects, i) })}>
              <div className="grid gap-3 sm:grid-cols-2">
                <Field label="Project name"><Input value={e.name} onChange={(ev) => patch({ name: ev.target.value })} /></Field>
                <Field label="Link (optional)"><Input type="url" value={e.url} placeholder="https://" onChange={(ev) => patch({ url: ev.target.value })} /></Field>
                <Field label="Technologies (comma separated)" className="sm:col-span-2"><ListInput value={e.technologies} onChange={(technologies) => patch({ technologies })} placeholder="Python, FastAPI, PostgreSQL" /></Field>
                <Field label="What it does" className="sm:col-span-2"><Textarea value={e.description} onChange={(ev) => patch({ description: ev.target.value })} /></Field>
                <Field label="Your contribution (one point per line)" className="sm:col-span-2">
                  <Textarea value={e.bullets.join("\n")} onChange={(ev) => patch({ bullets: ev.target.value.split("\n").filter((l) => l.trim() !== "") })} />
                </Field>
              </div>
            </ItemCard>
          );
        })}
      </div>
      <Button type="button" variant="secondary" size="sm" className="mt-3" onClick={add}><Plus className="size-4" /> Add project</Button>
    </Card>
  );
}

export function SkillsSection({ p, set }: Props) {
  const add = () => set({ ...p, skills: [...p.skills, { ...fresh, name: "", category: "", level: "", evidence: "" } as Skill] });
  return (
    <Card>
      <SectionTitle hint="List skills you can show. Anything unconfirmed is ignored when HireCheck writes for you.">Skills</SectionTitle>
      <div className="space-y-2">
        {p.skills.map((s, i) => {
          const patch = (x: Partial<Skill>) => set({ ...p, skills: upd(p.skills, i, x) });
          return (
            <div key={s.id ?? `n${i}`} className={`rounded-lg border p-2.5 ${s.confirmed ? "border-line" : "border-warn/40 bg-warn-soft/30"}`}>
              {!s.confirmed && <div className="mb-2"><ProvenanceBadge provenance={s.provenance} confirmed={false} /></div>}
              <div className="grid items-center gap-2 sm:grid-cols-[1.4fr_1fr_1fr_auto_auto]">
              <Input aria-label="Skill name" value={s.name} placeholder="Skill" onChange={(e) => patch({ name: e.target.value })} />
              <Select aria-label="Category" value={s.category} onChange={(e) => patch({ category: e.target.value })}>
                <option value="">Category</option>
                {["language", "framework", "tool", "domain", "soft"].map((c) => <option key={c} value={c}>{c}</option>)}
              </Select>
              <Select aria-label="Level" value={s.level} onChange={(e) => patch({ level: e.target.value })}>
                <option value="">Level</option>
                {["beginner", "intermediate", "advanced"].map((c) => <option key={c} value={c}>{c}</option>)}
              </Select>
              <Checkbox checked={s.confirmed} onChange={(confirmed) => patch({ confirmed })} label={<span className="text-[13px]">Confirmed</span>} />
              <button type="button" aria-label={`Remove ${s.name || "skill"}`} onClick={() => set({ ...p, skills: without(p.skills, i) })} className="justify-self-end text-steel hover:text-risk"><Trash2 className="size-4" /></button>
              </div>
            </div>
          );
        })}
      </div>
      <Button type="button" variant="secondary" size="sm" className="mt-3" onClick={add}><Plus className="size-4" /> Add skill</Button>
    </Card>
  );
}

export function AchievementsSection({ p, set }: Props) {
  const add = () => set({ ...p, achievements: [...p.achievements, { ...fresh, kind: "certification", title: "", issuer: "", year: null, detail: "" } as Achievement] });
  return (
    <Card>
      <SectionTitle hint="Certifications, awards and achievements you can document.">Certifications and achievements</SectionTitle>
      <div className="space-y-3">
        {p.achievements.map((a, i) => {
          const patch = (x: Partial<Achievement>) => set({ ...p, achievements: upd(p.achievements, i, x) });
          return (
            <ItemCard key={a.id ?? `n${i}`} title={a.title} fact={a} onChange={(confirmed) => patch({ confirmed })} onRemove={() => set({ ...p, achievements: without(p.achievements, i) })}>
              <div className="grid gap-3 sm:grid-cols-2">
                <Field label="Type">
                  <Select value={a.kind} onChange={(e) => patch({ kind: e.target.value })}>
                    <option value="certification">Certification</option>
                    <option value="achievement">Achievement</option>
                    <option value="award">Award</option>
                  </Select>
                </Field>
                <Field label="Title"><Input value={a.title} onChange={(e) => patch({ title: e.target.value })} /></Field>
                <Field label="Issuer (optional)"><Input value={a.issuer} onChange={(e) => patch({ issuer: e.target.value })} /></Field>
                <Field label="Year (optional)"><Input type="number" value={a.year ?? ""} onChange={(e) => patch({ year: e.target.value ? Number(e.target.value) : null })} /></Field>
              </div>
            </ItemCard>
          );
        })}
      </div>
      <Button type="button" variant="secondary" size="sm" className="mt-3" onClick={add}><Plus className="size-4" /> Add entry</Button>
    </Card>
  );
}

/** A labelled button group. Not a <label>: a label around several buttons would swallow their accessible names. */
function GroupField({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div role="group" aria-label={label}>
      <span className="mb-1.5 block text-[13.5px] font-medium">{label}</span>
      {children}
    </div>
  );
}

function Toggle({ options, value, onChange }: { options: string[]; value: string[]; onChange: (v: string[]) => void }) {
  return (
    <div className="flex flex-wrap gap-2">
      {options.map((o) => {
        const on = value.includes(o);
        return (
          <button key={o} type="button" aria-pressed={on} onClick={() => onChange(on ? value.filter((x) => x !== o) : [...value, o])} className={`h-9 rounded-lg border px-3.5 text-[14px] capitalize transition-colors ${on ? "border-accent bg-accent-soft font-medium text-accent-ink" : "border-line-strong bg-surface text-steel hover:text-ink"}`}>
            {o}
          </button>
        );
      })}
    </div>
  );
}

export function PreferencesSection({ p, set }: Props) {
  return (
    <Card>
      <SectionTitle hint="Used to rank roles and to guide the application agent. You can change these any time.">Job preferences</SectionTitle>
      <div className="grid gap-5">
        <Field label="Roles you want (comma separated)"><ListInput value={p.target_roles} onChange={(target_roles) => set({ ...p, target_roles })} placeholder="Backend Engineer Intern, Data Analyst" /></Field>
        <GroupField label="Job types"><Toggle options={JOB_TYPES} value={p.job_types} onChange={(job_types) => set({ ...p, job_types })} /></GroupField>
        <GroupField label="Work mode"><Toggle options={WORK_MODES} value={p.work_modes} onChange={(work_modes) => set({ ...p, work_modes })} /></GroupField>
        <Field label="Preferred locations (comma separated)"><ListInput value={p.preferred_locations} onChange={(preferred_locations) => set({ ...p, preferred_locations })} placeholder="Bengaluru, Pune, Remote" /></Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Experience level">
            <Select value={p.experience_level} onChange={(e) => set({ ...p, experience_level: e.target.value })}>
              <option value="">Not set</option>
              <option value="student">Student / intern</option>
              <option value="entry">Entry level</option>
              <option value="mid">Mid level</option>
              <option value="senior">Senior</option>
            </Select>
          </Field>
          <Field label="Stipend or salary expectation (optional)"><Input value={p.salary_expectation} onChange={(e) => set({ ...p, salary_expectation: e.target.value })} /></Field>
        </div>
        <Field label="Work authorisation (optional)" hint="Only you answer questions about work authorisation. HireCheck never assumes it or fills it in for you.">
          <Input value={p.work_authorization} onChange={(e) => set({ ...p, work_authorization: e.target.value })} />
        </Field>
      </div>
    </Card>
  );
}

export const emptyProfile = (): Profile => ({
  full_name: "", preferred_name: "", email: "", phone: "", city: "", country: "", headline: "", summary: "", linkedin_url: "", github_url: "", portfolio_url: "", other_links: [],
  target_roles: [], job_types: [], preferred_locations: [], work_modes: [], industries: [], experience_level: "", salary_expectation: "", work_authorization: "",
  educations: [], experiences: [], skills: [], projects: [], achievements: [],
});
