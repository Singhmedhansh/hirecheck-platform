"use client";

import type { Match } from "@/lib/types";
import { Badge, Card, Meter, Notice, SectionTitle } from "./ui";

function Chips({ items, tone }: { items: { skill: string; evidence?: string }[]; tone: "good" | "blue" | "warn" | "neutral" }) {
  if (!items.length) return <p className="text-[13.5px] text-steel">None.</p>;
  return (
    <ul className="flex flex-wrap gap-2">
      {items.map((i) => (
        <li key={i.skill}>
          <Badge tone={tone} title={i.evidence}>{i.skill}</Badge>
        </li>
      ))}
    </ul>
  );
}

/** Candidate fit. Deliberately separate from credibility and never shown with the same visual weight. */
export function MatchPanel({ m }: { m: Match }) {
  const g = m.skill_gap;
  return (
    <div className="space-y-5">
      <Card>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-xl">
            <p className="text-[13px] font-medium text-steel">Candidate match</p>
            <h2 className="mt-0.5 text-[22px] font-semibold">How your confirmed profile fits this listing</h2>
            <p className="mt-1 text-[14px] text-steel">{m.disclaimer}</p>
          </div>
          <p className="text-[44px] leading-none font-semibold tabular-nums">{Math.round(m.score)}<span className="text-[18px] font-normal text-steel"> / 100</span></p>
        </div>
        <ul className="mt-5 space-y-3">
          {m.breakdown.map((b) => (
            <li key={b.key}>
              <div className="flex items-baseline justify-between gap-3 text-[14px]">
                <span className="font-medium">{b.label} <span className="font-normal text-steel">· weight {b.weight}</span></span>
                <span className="text-steel">{b.score === null ? "Unknown" : `${b.points} of ${b.weight}`}</span>
              </div>
              <Meter value={b.score === null ? 0 : b.score} max={1} tone={b.score === null ? "neutral" : b.score >= 0.75 ? "good" : b.score >= 0.4 ? "warn" : "orange"} label={b.label} />
              <p className="mt-1 text-[13px] text-steel">{b.detail}</p>
            </li>
          ))}
        </ul>
        {m.unknowns.length > 0 && <div className="mt-4"><Notice kind="info" title="Not scored, because the information is missing">{m.unknowns.join(" ")}</Notice></div>}
      </Card>

      {m.eligibility_questions.length > 0 && (
        <Card>
          <SectionTitle hint="HireCheck never assumes these. Confirm them yourself before applying.">Questions only you can answer</SectionTitle>
          <ul className="list-disc space-y-1.5 pl-5 text-[14.5px]">{m.eligibility_questions.map((q) => <li key={q}>{q}</li>)}</ul>
        </Card>
      )}

      <Card>
        <SectionTitle hint={g.note}>Skill gap</SectionTitle>
        <div className="grid gap-5 sm:grid-cols-2">
          <div><p className="mb-2 text-[13.5px] font-semibold">Demonstrated</p><Chips items={g.demonstrated} tone="good" /></div>
          <div><p className="mb-2 text-[13.5px] font-semibold">Partly shown (related experience)</p><Chips items={g.partial} tone="blue" /></div>
          <div><p className="mb-2 text-[13.5px] font-semibold">Needs your confirmation</p><Chips items={g.needs_confirmation} tone="warn" /></div>
          <div><p className="mb-2 text-[13.5px] font-semibold">Not shown in your profile</p><Chips items={g.not_demonstrated} tone="neutral" /></div>
        </div>
        {g.learning_path.length > 0 && (
          <div className="mt-6 border-t border-line pt-5">
            <p className="mb-3 text-[14.5px] font-semibold">A practical way to close the gaps</p>
            <ol className="space-y-3">
              {g.learning_path.map((l) => (
                <li key={l.skill} className="rounded-lg border border-line p-3.5">
                  <p className="flex items-center gap-2 font-medium">{l.skill} <Badge tone={l.priority === "required" ? "orange" : "neutral"}>{l.priority}</Badge></p>
                  <p className="mt-1 text-[14px]">{l.project}</p>
                  <p className="mt-0.5 text-[13px] text-steel">Start with: {l.resource}</p>
                </li>
              ))}
            </ol>
            <p className="mt-3 text-[12.5px] text-steel">These suggestions are never added to your resume. Add a skill to your profile only once you can show it.</p>
          </div>
        )}
      </Card>
    </div>
  );
}
