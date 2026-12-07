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
      <a href="#main-content" className="sr-only z-50 rounded-lg bg-surface p-3 text-ink focus:not-sr-only focus:fixed focus:top-2 focus:left-2">Skip to content</a>
      <header className="glass-bar sticky top-0 z-30">
        <div className="mx-auto flex h-14 max-w-[72rem] items-center justify-between px-5 sm:px-8">
          <Logo />
          <nav aria-label="Account" className="flex items-center gap-1 sm:gap-2">
            <Link href="/login" className="inline-flex min-h-11 items-center rounded-lg px-2 text-sm text-steel sm:px-3 hover:text-ink">Sign in</Link>
            <Link href="/signup" className="inline-flex min-h-11 items-center rounded-lg bg-ink px-3 text-sm font-medium text-white sm:px-4 hover:bg-[#1b2c45]">Create account</Link>
          </nav>
        </div>
      </header>

      <main id="main-content" tabIndex={-1}>
        <section className="mx-auto grid max-w-[72rem] items-center gap-9 px-5 py-12 sm:px-8 sm:py-16 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,0.9fr)] lg:gap-14 lg:py-20">
          <div>
            <p className="text-sm font-medium text-accent">For students and early-career job seekers</p>
            <h1 className="mt-4 max-w-xl text-4xl leading-[1.07] font-semibold tracking-tight text-balance sm:text-5xl lg:text-6xl">
              Check a job offer before you apply.
            </h1>
            <p className="mt-5 max-w-xl text-base leading-relaxed text-steel sm:text-lg">
              Compare a job ad with official sources, see which claims still need evidence, and prepare an application using facts you can stand behind.
            </p>
            <div className="mt-7 flex flex-wrap items-center gap-4">
              <Link href="/signup" className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-ink px-5 text-sm font-medium text-white hover:bg-[#1b2c45]">
                Create an account <ArrowRight className="size-4" aria-hidden />
              </Link>
              <a href="#how-it-works" className="inline-flex min-h-11 items-center px-1 text-sm font-medium text-accent-ink underline underline-offset-4">How it works</a>
            </div>
          </div>

          <figure className="overflow-hidden rounded-2xl border border-line bg-surface shadow-sm">
            <figcaption className="border-b border-line bg-neutral-soft px-5 py-4 sm:px-6">
              <p className="text-sm font-semibold text-ink">Example verification report</p>
              <p className="mt-1 text-sm text-steel">Graduate software engineer</p>
            </figcaption>
            <dl className="divide-y divide-line px-5 sm:px-6">
              {[
                ["Job listing", "Supported", "Found on the employer’s careers page.", "bg-accent-soft text-accent-ink"],
                ["Recruiter identity", "Unknown", "No official source confirmed the sender.", "bg-neutral-soft text-ink"],
                ["Upfront payment", "Risk signal", "The message asks for a registration fee.", "bg-warn-soft text-warn"],
              ].map(([claim, status, evidence, tone]) => (
                <div key={claim} className="py-4">
                  <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                    <dt className="text-sm font-semibold text-ink">{claim}</dt>
                    <dd className={tone + " rounded-md px-2 py-1 text-xs font-medium"}>{status}</dd>
                  </div>
                  <dd className="mt-1.5 text-sm leading-relaxed text-steel">{evidence}</dd>
                </div>
              ))}
            </dl>
          </figure>
        </section>

        <section id="how-it-works" aria-labelledby="how-title" className="mx-auto max-w-[72rem] scroll-mt-20 px-5 pb-16 sm:px-8">
          <h2 id="how-title" className="mb-5 text-2xl font-semibold tracking-tight">From job ad to application</h2>
          <div className="grid gap-px overflow-hidden rounded-xl border border-line bg-line sm:grid-cols-2">
            {steps.map(({ Icon, title, body }) => (
              <div key={title} className="bg-surface p-6 sm:p-8">
                <Icon className="size-5 text-accent" aria-hidden />
                <h3 className="mt-4 text-[19px] font-semibold">{title}</h3>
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
