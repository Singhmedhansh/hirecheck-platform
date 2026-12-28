import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { FeatureDemo, ScamDemo } from "@/components/demo/FeatureDemo";
import { Logo } from "@/components/Logo";
import { GUIDES } from "@/lib/guides";

const cta = "inline-flex min-h-11 items-center gap-2 rounded-lg bg-ink px-5 text-sm font-medium text-white hover:bg-[#1b2c45]";

const path = [
  { title: "Add your profile", body: "Import your resume and confirm what is correct." },
  { title: "Check the job", body: "Find out if it is real before you spend time on it." },
  { title: "Prepare your application", body: "Get a tailored resume and email, by yourself or with the AI agent." },
  { title: "Approve and track", body: "Send only what you have read, then follow every reply." },
];

const trust = [
  { title: "The score measures evidence", body: "It shows how much of the job ad is supported by sources. It is not the chance that a job is genuine. A check that could not be finished is marked Unknown, and being a new company never counts as fraud." },
  { title: "A good match can still be a scam", body: "Credibility and fit are scored separately, so a job that suits you perfectly is still checked for fraud." },
  { title: "AI writes, you decide", body: "AI wording is optional. Any claim that is not in your confirmed profile is rejected, and nothing is sent without your approval." },
  { title: "Your data is yours", body: "Your profile goes to an AI provider only after you agree. You can export or delete everything in Settings at any time." },
];

export default function Home() {
  return (
    <div className="min-h-dvh">
      <a href="#main-content" className="sr-only z-50 rounded-lg bg-surface p-3 text-ink focus:not-sr-only focus:fixed focus:top-2 focus:left-2">Skip to content</a>
      <header className="glass-bar sticky top-0 z-30">
        <div className="mx-auto flex h-14 max-w-[72rem] items-center justify-between px-5 sm:px-8">
          <Logo />
          <nav aria-label="Main" className="flex items-center gap-1 sm:gap-2">
            <a href="#features" className="hidden min-h-11 items-center rounded-lg px-3 text-sm text-steel hover:text-ink md:inline-flex">Features</a>
            <a href="#trust" className="hidden min-h-11 items-center rounded-lg px-3 text-sm text-steel hover:text-ink md:inline-flex">How the score works</a>
            <Link href="/login" className="inline-flex min-h-11 items-center rounded-lg px-2 text-sm text-steel sm:px-3 hover:text-ink">Sign in</Link>
            <Link href="/signup" className="inline-flex min-h-11 items-center rounded-lg bg-ink px-3 text-sm font-medium text-white sm:px-4 hover:bg-[#1b2c45]">Create account</Link>
          </nav>
        </div>
      </header>

      <main id="main-content" tabIndex={-1}>
        <section className="mx-auto grid max-w-[72rem] items-center gap-9 px-5 py-12 sm:px-8 sm:py-16 lg:grid-cols-[minmax(0,1.05fr)_minmax(0,0.95fr)] lg:gap-14 lg:py-20">
          <div>
            <h1 className="max-w-xl text-4xl leading-[1.07] font-semibold tracking-tight text-balance sm:text-5xl lg:text-6xl">Check a job offer before you apply.</h1>
            <p className="mt-5 max-w-xl text-base leading-relaxed text-steel sm:text-lg">
              HireCheck finds the warning signs in fake job offers. For the real ones, it helps you build a tailored resume, write to the hiring team and track your application.
            </p>
            <div className="mt-7 flex flex-wrap items-center gap-4">
              <Link href="/signup" className={cta}>Create an account <ArrowRight className="size-4" aria-hidden /></Link>
              <a href="#features" className="inline-flex min-h-11 items-center px-1 text-sm font-medium text-accent-ink underline underline-offset-4">See how each feature works</a>
            </div>
          </div>
          <div>
            <ScamDemo />
            <p className="sr-only">Example: a message promises a guaranteed job, asks for a registration fee and a one-time password. HireCheck marks those three phrases and rates the message High Risk.</p>
          </div>
        </section>

        <section aria-labelledby="path-title" className="border-y border-line bg-surface">
          <div className="mx-auto max-w-[72rem] px-5 py-12 sm:px-8">
            <h2 id="path-title" className="text-2xl font-semibold sm:text-[28px]">From job ad to application in four steps</h2>
            <ol className="mt-7 grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-4">
              {path.map((p, i) => (
                <li key={p.title} className="border-t-2 border-accent pt-4">
                  <h3 className="text-[17px] font-semibold"><span className="text-accent">{i + 1}.</span> {p.title}</h3>
                  <p className="mt-1.5 text-[15px] leading-relaxed text-steel">{p.body}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section id="features" aria-labelledby="features-title" className="mx-auto max-w-[72rem] scroll-mt-16 px-5 pt-16 sm:px-8 sm:pt-20">
          <h2 id="features-title" className="text-3xl font-semibold sm:text-4xl">Every feature, step by step</h2>
          <p className="mt-3 max-w-2xl text-[16px] leading-relaxed text-steel">Each walkthrough plays by itself. Select a step to jump to it, or press pause. The people and employers shown are made up.</p>
          <nav aria-label="Features" className="mt-6 flex flex-wrap gap-2">
            {GUIDES.map((g) => <a key={g.id} href={`#${g.id}`} className="inline-flex min-h-10 items-center rounded-lg border border-line-strong bg-surface px-3.5 text-[14px] font-medium hover:border-accent hover:text-accent-ink">{g.screen}</a>)}
          </nav>
          <div className="mt-6 divide-y divide-line">
            {GUIDES.map((g) => (
              <article key={g.id} id={g.id} aria-labelledby={`${g.id}-title`} className="scroll-mt-14 py-12 sm:py-16">
                <FeatureDemo id={g.id}>
                  <p className="text-[14px] font-medium text-accent">{g.screen}</p>
                  <h3 id={`${g.id}-title`} className="mt-1.5 text-[26px] leading-tight font-semibold text-balance sm:text-[30px]">{g.title}</h3>
                  <p className="mt-2.5 text-[16px] leading-relaxed text-steel">{g.summary}</p>
                </FeatureDemo>
              </article>
            ))}
          </div>
        </section>

        <section id="trust" aria-labelledby="trust-title" className="scroll-mt-14 border-y border-line bg-surface">
          <div className="mx-auto max-w-[72rem] px-5 py-16 sm:px-8">
            <h2 id="trust-title" className="max-w-2xl text-3xl font-semibold text-balance">What the score means, and how your data is used</h2>
            <dl className="mt-8 grid gap-x-12 gap-y-8 md:grid-cols-2">
              {trust.map((t) => <div key={t.title}><dt className="text-[18px] font-semibold">{t.title}</dt><dd className="mt-1.5 text-[15px] leading-relaxed text-steel">{t.body}</dd></div>)}
            </dl>
          </div>
        </section>

        <section className="mx-auto max-w-[72rem] px-5 py-16 sm:px-8 sm:py-20">
          <h2 className="max-w-xl text-3xl font-semibold text-balance sm:text-4xl">Got a job message you are not sure about?</h2>
          <p className="mt-3 max-w-xl text-[16px] leading-relaxed text-steel">Create an account, paste it in and see what the evidence says.</p>
          <Link href="/signup" className={cta + " mt-6"}>Create an account <ArrowRight className="size-4" aria-hidden /></Link>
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
