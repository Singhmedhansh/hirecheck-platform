"use client";

import { guide, type GuideId } from "@/lib/guides";
import { cn } from "@/lib/utils";
import { Player, useDemo } from "./Player";
import { ScamScene, SCENES } from "./scenes";

/** Numbered steps next to a walkthrough that plays them. Choosing a step shows it. */
export function FeatureDemo({ id, children }: { id: GuideId; children?: React.ReactNode }) {
  const g = guide(id);
  const demo = useDemo(g.steps.length);
  const Scene = SCENES[id];
  return (
    <div className="grid items-center gap-7 lg:grid-cols-[minmax(0,0.85fr)_minmax(0,1.15fr)] lg:gap-12">
      <div className="min-w-0">
        {children}
        <ol className={cn("space-y-1", children && "mt-5")}>
          {g.steps.map((st, i) => {
            const on = i === demo.step;
            return (
              <li key={st.title}>
                <button type="button" onClick={() => demo.pick(i)} aria-current={on ? "step" : undefined} className={cn("flex w-full gap-3 rounded-lg px-3 py-2.5 text-left transition-colors", on ? "bg-accent-soft" : "hover:bg-neutral-soft")}>
                  <span className={cn("mt-px grid size-6 shrink-0 place-items-center rounded-full text-[12.5px] font-semibold", on ? "bg-accent text-white" : "bg-neutral-soft text-ink")}>{i + 1}</span>
                  <span className="min-w-0"><b className="block text-[15px] font-semibold">{st.title}</b><span className="block text-[14px] leading-relaxed text-steel">{st.body}</span></span>
                </button>
              </li>
            );
          })}
        </ol>
      </div>
      <Player demo={demo} count={g.steps.length} screen={g.screen}><Scene s={demo.step} /></Player>
    </div>
  );
}

export function ScamDemo() {
  const demo = useDemo(3);
  return <Player demo={demo} count={3} screen="A message you might receive"><ScamScene s={demo.step} /></Player>;
}
