import { Check, CircleHelp, FileText, Mail, Paperclip, TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";
import type { GuideId } from "@/lib/guides";
import { cn } from "@/lib/utils";

// Small drawings of the real screens. People, employers and numbers in them are made up.
type P = { s: number };

const In = ({ on, children, className, delay = 0 }: { on: boolean; children: ReactNode; className?: string; delay?: number }) => (
  <div className={cn("transition-[opacity,transform] duration-500", on ? "opacity-100" : "translate-y-2 opacity-0", className)} style={{ transitionDelay: on ? `${delay}ms` : "0ms" }}>{children}</div>
);
const View = ({ on, children }: { on: boolean; children: ReactNode }) => (
  <div className={cn("absolute inset-0 flex flex-col justify-center gap-3 p-4 transition-[opacity,transform] duration-500 *:shrink-0 sm:gap-3.5 sm:px-8 sm:py-5", on ? "opacity-100" : "pointer-events-none translate-y-3 opacity-0")}>{children}</div>
);
const Box = ({ children, className }: { children: ReactNode; className?: string }) => <div className={cn("rounded-lg border border-line bg-surface p-3 text-[13px] leading-snug", className)}>{children}</div>;
const Btn = ({ children, tap, pressed }: { children: ReactNode; tap?: string; pressed?: boolean }) => (
  <span data-tap={tap} className={cn("inline-flex h-9 w-fit items-center rounded-lg px-3.5 text-[13px] font-medium text-white transition-colors", pressed ? "bg-accent" : "bg-ink")}>{children}</span>
);
const TONE = { good: "bg-good-soft text-accent-ink", warn: "bg-warn-soft text-warn", risk: "bg-risk-soft text-risk", grey: "bg-neutral-soft text-ink", blue: "bg-blue-soft text-blue" };
const Tag = ({ tone, children }: { tone: keyof typeof TONE; children: ReactNode }) => <span className={cn("inline-block shrink-0 rounded-md px-2 py-0.5 text-[12px] font-medium whitespace-nowrap", TONE[tone])}>{children}</span>;
const Line = ({ label, children }: { label: string; children: ReactNode }) => <div><p className="mb-1 text-[12px] text-steel">{label}</p><div className="flex min-h-9 items-center rounded-lg border border-line-strong bg-surface px-3 py-1.5 text-[13px]">{children}</div></div>;
const Tick = ({ on, children, tap }: { on: boolean; children: ReactNode; tap?: string }) => (
  <p className="flex items-start gap-2 text-[13px]"><span data-tap={tap} className={cn("mt-0.5 grid size-4 shrink-0 place-items-center rounded border transition-colors", on ? "border-accent bg-accent text-white" : "border-line-strong bg-surface")}>{on && <Check className="size-3" />}</span><span>{children}</span></p>
);
const Type = ({ on, children }: { on: boolean; children: ReactNode }) => <span className={cn("inline-block", on ? "demo-type" : "opacity-0")}>{children}</span>;

const Mark = ({ on, children }: { on: boolean; children: ReactNode }) => <span className={cn("rounded px-0.5 transition-colors duration-500", on && "bg-risk-soft font-medium text-risk")}>{children}</span>;

export function ScamScene({ s }: P) {
  return (
    <div className="absolute inset-0 flex flex-col gap-3 p-4 sm:p-5">
      <Box className="rounded-2xl rounded-tl-sm p-3.5 text-[13.5px] leading-relaxed">
        URGENT hiring! Data entry from home, Rs 45,000 a week. <Mark on={s >= 1}>Selection guaranteed, no interview.</Mark> <Mark on={s >= 1}>Pay Rs 1,500 registration fee</Mark> today and <Mark on={s >= 1}>share the OTP we send</Mark> to activate your account.
      </Box>
      <div className="space-y-2">
        {["Asks you to pay to get the job", "Asks for a one-time password", "Promises a job with no interview"].map((x, i) => (
          <In key={x} on={s >= 1} delay={500 + i * 350}><p className="flex items-center gap-2 text-[13.5px]"><TriangleAlert className="size-4 shrink-0 text-risk" /> {x}</p></In>
        ))}
      </div>
      <In on={s >= 2} className="mt-auto"><div className="rounded-xl bg-risk-soft p-4 text-risk"><p className="text-[22px] leading-tight font-semibold">High Risk</p><p className="mt-1 text-[13.5px]">Do not pay, and do not share the OTP.</p></div></In>
    </div>
  );
}

function VerifyScene({ s }: P) {
  const rows: [string, string, "good" | "grey"][] = [["The job is on the employer’s careers page", "Supported", "good"], ["The website belongs to the employer", "Supported", "good"], ["The application link is official", "Supported", "good"], ["Who the recruiter is", "Unknown", "grey"]];
  return (
    <>
      <View on={s === 0}>
        <Line label="Message or job description"><span className="py-1"><Type on={s === 0}>Backend Intern at Acme Software.</Type><br />Apply at careers.acme.example</span></Line>
        <Btn tap="0">Read this text</Btn>
      </View>
      <View on={s === 1}>
        <Line label="Employer">Acme Software</Line><Line label="Role">Backend Intern</Line><Line label="Employer website">acme.example</Line>
        <Btn tap="1">Verify opportunity</Btn>
      </View>
      <View on={s >= 2}>
        <Box className={cn("flex items-center justify-between gap-3 transition-opacity duration-500", s >= 3 ? "opacity-100" : "opacity-60")}>
          <div><p className="text-[12px] text-steel">Credibility assessment</p><p className="text-[19px] leading-tight font-semibold">{s >= 3 ? "Strongly Supported" : "Checking sources…"}</p><div className={cn("mt-1.5", s < 3 && "invisible")}><Tag tone="good">Risk: Low</Tag></div></div>
          <p className="text-[34px] leading-none font-semibold tabular-nums">{s >= 3 ? 92 : "…"}<span className="text-[13px] font-normal text-steel"> / 100</span></p>
        </Box>
        <Box className="space-y-2.5">
          {rows.map(([t, st, tone], i) => (
            <In key={t} on={s >= 2} delay={i * 450}><p className="flex items-center justify-between gap-2"><span className="flex min-w-0 items-center gap-2">{tone === "good" ? <Check className="size-4 shrink-0 text-good" /> : <CircleHelp className="size-4 shrink-0 text-steel" />}{t}</span><Tag tone={tone}>{st}</Tag></p></In>
          ))}
        </Box>
      </View>
    </>
  );
}

function ProfileScene({ s }: P) {
  return (
    <>
      <View on={s === 0}>
        <div className="grid h-48 place-items-center rounded-xl border-2 border-dashed border-line-strong bg-surface text-center">
          <div><In on={s === 0} delay={500}><span className="mx-auto flex w-fit items-center gap-2 rounded-lg bg-accent-soft px-3 py-2 text-[13px] font-medium text-accent-ink"><FileText className="size-4" /> asha-resume.pdf</span></In><div className="mt-4"><Btn tap="0">Choose a file</Btn></div></div>
        </div>
        <In on={s === 0} delay={1500}><p className="text-[13px] text-steel">Reading your education, skills and projects…</p></In>
      </View>
      <View on={s === 1}>
        <Box className="space-y-3">
          <p className="font-semibold">Is this correct?</p>
          <Tick on={s >= 1} tap="1">B.E. Computer Science</Tick><Tick on={s >= 1}>Python, SQL, React</Tick><Tick on={s >= 1}>Project: Library booking app</Tick><Tick on={false}>Rust <span className="text-steel">(not confirmed, so never used)</span></Tick>
        </Box>
      </View>
      <View on={s === 2}>
        <Line label="Target roles"><Type on={s === 2}>Backend Intern, Data Analyst</Type></Line><Line label="Preferred locations">Bengaluru, Remote</Line>
        <div className="flex items-center gap-3"><Btn tap="2">Save profile</Btn><In on={s === 2} delay={1700}><span className="text-[13px] font-medium text-accent-ink">Profile 100% complete</span></In></div>
      </View>
    </>
  );
}

function DiscoverScene({ s }: P) {
  const jobs: [string, string, number][] = [["Backend Intern", "Acme Software · Bengaluru", 88], ["Software Engineer Intern", "Northline Labs · Remote", 74], ["Data Intern", "Brightpath · Bengaluru", 61]];
  return (
    <>
      <View on={s <= 1}>
        <p className="text-[13px] font-semibold">Employer job boards</p>
        <div className="flex flex-wrap gap-2">{["Acme Software", "Northline Labs", "Brightpath"].map((x, i) => <span key={x} data-tap={i === 1 ? "0" : undefined} className="rounded-lg border border-accent bg-accent-soft px-3 py-1.5 text-[13px] text-accent-ink">{x} ✓</span>)}</div>
        <Line label="Skills">Python, SQL, React</Line><Line label="Location">Bengaluru</Line>
        <Btn tap="1" pressed={s === 1}>{s === 1 ? "Searching…" : "Search"}</Btn>
      </View>
      <View on={s === 2}>
        {jobs.map(([t, c, m], i) => (
          <In key={t} on={s === 2} delay={i * 350}><Box className="flex items-center justify-between gap-3"><div className="min-w-0"><p className="truncate font-semibold">{t}</p><p className="truncate text-steel">{c}</p></div><div className="flex items-center gap-3"><span className="text-right"><span className="block text-[11.5px] text-steel">Match</span><b className="text-[18px] leading-none tabular-nums">{m}</b></span><Btn tap={i === 0 ? "2" : undefined}>Verify</Btn></div></Box></In>
        ))}
      </View>
    </>
  );
}

const Bar = ({ w, dark }: { w: string; dark?: boolean }) => <span className={cn("block h-1.5 rounded-full", dark ? "bg-line-strong" : "bg-neutral-soft")} style={{ width: w }} />;

function ResumeScene({ s }: P) {
  return (
    <>
      <View on={s === 0}><Line label="Tailor for">Backend Intern, Acme Software</Line><Tick on>Write the summary with AI</Tick><Btn tap="0">Generate draft</Btn></View>
      <div className={cn("absolute inset-0 grid grid-cols-[1.1fr_1fr] gap-3 p-4 transition-opacity duration-500 sm:p-5", s >= 1 ? "opacity-100" : "opacity-0")}>
        <div className="space-y-2.5 rounded-md border border-line bg-surface p-3.5 shadow-sm">
          <p className="text-[15px] font-semibold">Asha Rao</p><Bar w="70%" dark /><Bar w="92%" /><Bar w="84%" />
          <p className="pt-1 text-[11.5px] font-semibold text-steel">Skills</p>
          <p className="text-[12.5px]"><Mark2 on={s >= 1}>Python</Mark2>, <Mark2 on={s >= 1}>SQL</Mark2>, React</p>
          <p className="pt-1 text-[11.5px] font-semibold text-steel">Projects</p>
          <p data-tap="2" className={cn("rounded text-[12.5px] leading-snug", s === 2 && "outline-2 outline-offset-2 outline-blue")}>Built a library booking app used by 40 classmates.</p><Bar w="88%" /><Bar w="60%" />
        </div>
        <div className="space-y-3">
          <Box><p className="font-semibold">Fit for this job</p><div className="mt-2 flex flex-wrap gap-1.5"><Tag tone="good">Python</Tag><Tag tone="good">SQL</Tag><Tag tone="warn">Docker missing</Tag></div></Box>
          <In on={s >= 2}><Tick on={s >= 2}>Everything here is true</Tick></In>
          <In on={s >= 3} className="space-y-2"><p data-tap="3" className="flex items-center gap-2 rounded-lg bg-accent-soft px-2.5 py-2 text-[12.5px] font-medium text-accent-ink"><FileText className="size-4 shrink-0" /> PDF</p><p className="flex items-center gap-2 rounded-lg bg-accent-soft px-2.5 py-2 text-[12.5px] font-medium text-accent-ink"><FileText className="size-4 shrink-0" /> Word file</p></In>
        </div>
      </div>
    </>
  );
}
const Mark2 = ({ on, children }: { on: boolean; children: ReactNode }) => <span className={cn("rounded px-0.5 transition-colors duration-700", on && "bg-accent-soft font-medium text-accent-ink")}>{children}</span>;

function ApplyScene({ s }: P) {
  return (
    <>
      <View on={s === 0}><Line label="Job">Backend Intern, Acme Software</Line><Tick on>Write it with AI</Tick><Btn tap="0">Prepare my application</Btn></View>
      <View on={s === 1}>
        <Box><div className="flex flex-wrap items-center justify-between gap-2"><b className="break-all">careers@acme.example</b><Tag tone="good">For applications</Tag></div><p className="mt-1.5 text-steel">Found on the employer’s careers page</p><div className="mt-3"><Btn tap="1">Use this</Btn></div></Box>
        <In on={s === 1} delay={1200}><p className="text-[13px] text-steel">No address published? HireCheck tells you, and leaves the box empty.</p></In>
      </View>
      <View on={s >= 2}>
        <Box className="space-y-2">
          <p className="border-b border-line pb-2"><span className="text-steel">Subject</span> &nbsp;<b>Application for Backend Intern</b></p>
          <p>Dear Hiring Team,</p><p>I am a computer science student applying for the Backend Intern role. I used Python and SQL to build a library booking app for my class.</p>
          <p className="flex w-fit items-center gap-1.5 rounded-md bg-neutral-soft px-2 py-1 text-[12.5px]"><Paperclip className="size-3.5" /> Asha-Rao-Resume.pdf</p>
        </Box>
        <Tick on={s >= 3}>I have read the email and resume, and everything in them is true.</Tick>
        <div className="flex flex-wrap items-center gap-3"><Btn tap="3" pressed={s >= 3}>Approve and send</Btn><In on={s >= 3} delay={1300}><Tag tone="good">Sent and added to tracker</Tag></In></div>
      </View>
    </>
  );
}

function AgentScene({ s }: P) {
  const jobs: [string, string, "good" | "risk"][] = [["Backend Intern, Acme Software", "Ready", "good"], ["Software Intern, Northline Labs", "Ready", "good"], ["Data Entry, Quick Cash Jobs", "Held back", "risk"]];
  return (
    <>
      <View on={s === 0}><Line label="Your goal"><Type on={s === 0}>Find software internships in Bengaluru</Type></Line><Tick on>Tailor resumes and write emails with AI</Tick><Btn tap="0">Start the agent</Btn></View>
      <View on={s >= 1}>
        <Box><p className="font-semibold">Plan <span className="font-normal text-steel">· Decided by AI</span></p><p className="mt-1">Acme Software and Northline Labs, because both hire interns in Bengaluru.</p></Box>
        {jobs.map(([t, st, tone], i) => (
          <In key={t} on={s >= 2} delay={i * 600}><Box className="flex flex-wrap items-center justify-between gap-x-2 gap-y-1 py-2.5"><span className="font-medium">{t}</span><Tag tone={tone}>{st}</Tag></Box></In>
        ))}
        <In on={s >= 3}><p data-tap="3" className="w-fit rounded-lg bg-warn-soft px-3 py-2 text-[13px] font-medium text-warn">2 applications are waiting for your approval</p></In>
      </View>
    </>
  );
}

function ApprovalScene({ s }: P) {
  return (
    <View on>
      <Box className="space-y-2">
        <div className="flex items-start justify-between gap-2"><p className="text-[14px] font-semibold">Email Acme Software about Backend Intern</p><Tag tone={s >= 2 ? "good" : "warn"}>{s >= 2 ? "Done" : "Pending"}</Tag></div>
        {[["To", "careers@acme.example"], ["Source", "Employer’s careers page"], ["Attached", "Asha-Rao-Resume.pdf"]].map(([k, v]) => <p key={k} className="flex gap-3"><span className="w-16 shrink-0 text-steel">{k}</span><span className="font-medium break-all">{v}</span></p>)}
        <p data-tap="0" className="rounded-md bg-neutral-soft p-2.5">Dear Hiring Team, I am a computer science student applying for the Backend Intern role…</p>
      </Box>
      <Tick on={s >= 1} tap="1">I have read this email and its attachments, and everything in them is true.</Tick>
      <div className="flex items-center gap-2"><Btn tap="2" pressed={s >= 2}>{s >= 2 ? "Email sent" : "Approve and send"}</Btn><span className="inline-flex h-9 items-center rounded-lg border border-line-strong bg-surface px-3.5 text-[13px] font-medium">Reject</span></div>
    </View>
  );
}

function OutreachScene({ s }: P) {
  return (
    <>
      <View on={s <= 1}>
        <Line label="Recipient email"><Type on={s <= 1}>meera@acme.example</Type></Line>
        <div data-tap="0"><Line label="Where this address came from">She gave it to me at a campus event</Line></div>
        <div className="flex gap-2">{["Professional", "Concise", "Warm"].map((t) => <span key={t} className={cn("rounded-lg border px-3 py-1.5 text-[13px] transition-colors", s === 1 && t === "Warm" ? "border-accent bg-accent-soft font-medium text-accent-ink" : "border-line-strong bg-surface")}>{t}</span>)}</div>
        <Btn tap="1">Draft email</Btn>
      </View>
      <View on={s === 2}>
        <Box className="space-y-2"><p className="border-b border-line pb-2"><span className="text-steel">To</span> &nbsp;<b>meera@acme.example</b></p><p>Hello Meera,</p><p>It was good to meet you at the campus event. I would like to be considered for the Backend Intern role, and my resume is attached.</p><p>Asha</p></Box>
        <div className="flex flex-wrap gap-2"><Btn tap="2">Approve and send</Btn><span className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-line-strong bg-surface px-3.5 text-[13px] font-medium"><Mail className="size-4" /> Open in my email app</span></div>
      </View>
    </>
  );
}

function TrackerScene({ s }: P) {
  const card = (t: string, c: string, tap?: string, extra?: ReactNode) => <div data-tap={tap} className="rounded-lg border border-line bg-surface p-2.5"><p className="text-[12.5px] leading-snug font-medium">{t}</p><p className="text-[12px] text-steel">{c}</p>{extra}</div>;
  return (
    <div className="absolute inset-0 grid grid-cols-3 gap-2 p-3 sm:gap-3 sm:p-5">
      {["Ready", "Applied", "In progress"].map((col, i) => (
        <div key={col} className="space-y-2 rounded-xl bg-neutral-soft p-2">
          <p className="px-0.5 text-[12.5px] font-semibold">{col}</p>
          {i === 0 && card("Data Intern", "Brightpath")}
          {i === 1 && <>{card("Software Intern", "Northline Labs", "0")}<div className={cn("transition-opacity duration-500", s >= 1 ? "opacity-20" : "opacity-100")}>{card("Backend Intern", "Acme Software")}</div></>}
          {i === 2 && <In on={s >= 1}>{card("Backend Intern", "Acme Software", "1 2", <><div className="mt-1.5"><Tag tone="good">Interview</Tag></div><In on={s >= 2} delay={500}><p className="mt-1.5 text-[12px] font-medium text-warn">Follow up Friday</p></In></>)}</In>}
        </div>
      ))}
    </div>
  );
}

export const SCENES: Record<GuideId, (p: P) => ReactNode> = {
  verify: VerifyScene, profile: ProfileScene, discover: DiscoverScene, resume: ResumeScene, apply: ApplyScene, agent: AgentScene, approvals: ApprovalScene, outreach: OutreachScene, tracker: TrackerScene,
};
