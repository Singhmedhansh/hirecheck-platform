import { ArrowRight, FileCheck2, Gauge, ListChecks, Lock, Search, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { Logo } from "@/components/Logo";

const steps = [
  { Icon: ShieldCheck, title: "Verify the opportunity", body: "Paste a message, add a link or upload a notice. Each claim is checked against official sources and shown with its evidence, its source and its limits." },
  { Icon: Search, title: "Find roles that fit", body: "Read employer job boards you add and, when the server has a search provider, the wider web. Every result is ranked against your confirmed profile." },
  { Icon: FileCheck2, title: "Apply truthfully", body: "Resumes and letters are built only from facts you confirmed. Anything the job asks for that you have not shown is listed as a gap, never written in." },
  { Icon: ListChecks, title: "Stay in control", body: "Emails and applications are sent only after you approve that exact action. Everything else is a prepared pack and an official link." },
];

export default function Home() {
  return (
    <div className="min-h-dvh">
      <header className="glass-bar sticky top-0 z-30">
        <div className="mx-auto flex h-14 max-w-[72rem] items-center justify-between px-5 sm:px-8">
          <Logo />
          <nav className="flex items-center gap-2">
            <Link href="/login" className="rounded-lg px-3 py-2 text-sm text-steel hover:text-ink">Sign in</Link>
            <Link href="/signup" className="rounded-lg bg-ink px-4 py-2 text-sm font-medium text-white hover:bg-[#1b2c45]">Create account</Link>
          </nav>
        </div>
      </header>

      <main>
        <section className="mx-auto max-w-[72rem] px-5 pt-16 pb-14 sm:px-8 sm:pt-24">
          <p className="rise text-sm font-medium text-accent">For students and early-career job seekers</p>
          <h1 className="rise mt-3 max-w-3xl text-[40px] leading-[1.04] font-semibold sm:text-[60px]" style={{ animationDelay: "60ms" }}>
            Is this job real?<br />
            <span className="text-steel">Check it before you share anything.</span>
          </h1>
          <p className="rise mt-6 max-w-2xl text-[18px] leading-relaxed text-steel" style={{ animationDelay: "120ms" }}>
            HireCheck compares a job ad with official sources, shows the evidence behind every finding, and separates what is confirmed from what is unknown. Then it helps you prepare an accurate application and keeps track of it.
          </p>
          <div className="rise mt-8 flex flex-wrap items-center gap-3" style={{ animationDelay: "180ms" }}>
            <Link href="/signup" className="inline-flex h-11 items-center gap-2 rounded-lg bg-ink px-5 text-[15px] font-medium text-white hover:bg-[#1b2c45]">
              Start with your profile <ArrowRight className="size-4" aria-hidden />
            </Link>
            <Link href="/login" className="inline-flex h-11 items-center rounded-lg border border-line-strong bg-surface px-5 text-[15px] font-medium hover:bg-neutral-soft">Sign in</Link>
          </div>
        </section>

        <section className="mx-auto max-w-[72rem] px-5 pb-16 sm:px-8">
          <div className="grid gap-px overflow-hidden rounded-xl border border-line bg-line sm:grid-cols-2">
            {steps.map(({ Icon, title, body }) => (
              <div key={title} className="bg-surface p-6 sm:p-8">
                <Icon className="size-5 text-accent" aria-hidden />
                <h2 className="mt-4 text-[19px] font-semibold">{title}</h2>
                <p className="mt-2 text-[15px] leading-relaxed text-steel">{body}</p>
              </div>
            ))}
          </div>
        </section>

        <section className="mx-auto grid max-w-[72rem] gap-8 px-5 pb-24 sm:px-8 lg:grid-cols-2">
          <div>
            <h2 className="text-[28px] font-semibold">What the score means, and what it does not</h2>
            <p className="mt-3 text-[16px] leading-relaxed text-steel">
              The credibility score shows how much of what an ad claims has been supported by evidence. It is not a probability that a job is genuine or fake. It always appears with its coverage, such as “5 of 7 checks completed”. A check that could not be completed is shown as unknown, and a new company or a missing review is never treated as proof of fraud.
            </p>
          </div>
          <div className="grid gap-4 self-start">
            <div className="flex gap-3 rounded-xl border border-line bg-surface p-5">
              <Gauge className="mt-0.5 size-5 shrink-0 text-accent" aria-hidden />
              <p className="text-[15px] text-steel"><b className="text-ink">Credibility and fit are separate.</b> A genuine job can be a poor match, and a good match can still be a scam.</p>
            </div>
            <div className="flex gap-3 rounded-xl border border-line bg-surface p-5">
              <Lock className="mt-0.5 size-5 shrink-0 text-accent" aria-hidden />
              <p className="text-[15px] text-steel"><b className="text-ink">Your data stays yours.</b> Profiles and resumes are stored per account, never sent to a cloud AI without your explicit consent, and you can export or delete everything.</p>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-line bg-surface">
        <div className="mx-auto flex max-w-[72rem] flex-wrap items-center justify-between gap-3 px-5 py-6 text-[13px] text-steel sm:px-8">
          <Logo />
          <p>RVCE · Applied Design Thinking Lab. HireCheck is an aid to your judgement, not a guarantee.</p>
        </div>
      </footer>
    </div>
  );
}
