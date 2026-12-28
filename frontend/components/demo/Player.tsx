"use client";

import { Pause, Play } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { cn } from "@/lib/utils";

export const STEP_MS = 3600;

/** Moves through the steps on its own while it is on screen, until the viewer pauses it or picks a step. */
export function useDemo(count: number) {
  const [step, setStep] = useState(0);
  const [wanted, setWanted] = useState(true);
  const [visible, setVisible] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const io = new IntersectionObserver(([e]) => setVisible(e.isIntersecting && !still), { threshold: 0.4 });
    io.observe(el);
    return () => io.disconnect();
  }, []);

  const playing = wanted && visible;
  useEffect(() => {
    if (!playing) return;
    const t = setTimeout(() => setStep((s) => (s + 1) % count), STEP_MS);
    return () => clearTimeout(t);
  }, [playing, step, count]);

  return {
    ref, step, playing,
    pick: (i: number) => { setWanted(false); setStep(i); },
    toggle: () => { if (playing) setWanted(false); else { setWanted(true); setVisible(true); } },
  };
}
export type Demo = ReturnType<typeof useDemo>;

/** The window a walkthrough plays in. The picture is decorative: the numbered steps beside it say the same in text. */
export function Player({ demo, count, screen, children }: { demo: Demo; count: number; screen: string; children: React.ReactNode }) {
  const { ref, step, playing } = demo;
  const stage = useRef<HTMLDivElement>(null);
  const [at, setAt] = useState<{ x: number; y: number } | null>(null);

  // The pointer goes to whatever the scene marks as this step's target, so it is right at every screen size.
  useEffect(() => {
    const place = () => {
      const box = stage.current;
      const target = box?.querySelector(`[data-tap~="${step}"]`);
      if (!box || !target) return setAt(null);
      const b = box.getBoundingClientRect();
      const t = target.getBoundingClientRect();
      setAt({ x: t.left - b.left + Math.min(t.width * 0.6, t.width - 6), y: t.top - b.top + t.height * 0.6 });
    };
    const t = setTimeout(place, 250);
    window.addEventListener("resize", place);
    return () => { clearTimeout(t); window.removeEventListener("resize", place); };
  }, [step]);

  return (
    <div ref={ref} className="overflow-hidden rounded-2xl border border-line bg-surface shadow-[0_18px_50px_-30px_rgba(15,27,45,0.45)]">
      <div className="flex items-center justify-between gap-3 border-b border-line bg-neutral-soft px-4 py-2.5 text-[13px]">
        <span className="truncate font-medium text-ink">{screen}</span>
        <span className="shrink-0 text-steel">Example</span>
      </div>
      <div ref={stage} aria-hidden className="relative h-[21rem] overflow-hidden bg-paper select-none sm:h-[22.5rem]">
        {children}
        <svg viewBox="0 0 24 24" className="demo-pointer absolute top-0 left-0 z-20 size-6 drop-shadow" style={{ transform: at ? `translate(${at.x}px, ${at.y}px)` : "translate(50%, 24rem)", opacity: at ? 1 : 0 }}>
          <path d="M5 2.5v16l4.3-3.9 2.8 6.4 2.8-1.2-2.8-6.3h5.9L5 2.5Z" fill="#0f1b2d" stroke="#fff" strokeWidth="1.5" strokeLinejoin="round" />
        </svg>
      </div>
      <div className="flex items-center gap-3 border-t border-line px-3 py-2">
        <button type="button" onClick={demo.toggle} aria-label={playing ? `Pause the ${screen} walkthrough` : `Play the ${screen} walkthrough`} className="grid size-9 shrink-0 place-items-center rounded-full bg-ink text-white hover:bg-[#1b2c45]">
          {playing ? <Pause className="size-4" aria-hidden /> : <Play className="size-4 translate-x-px" aria-hidden />}
        </button>
        <div className="flex flex-1 gap-1.5" aria-hidden>
          {Array.from({ length: count }, (_, i) => (
            <span key={i} className="h-1.5 flex-1 overflow-hidden rounded-full bg-neutral-soft">
              <span key={`${i}-${step}-${playing}`} className={cn("block h-full origin-left rounded-full bg-accent", i > step && "scale-x-0", i === step && playing && "demo-progress")} style={{ animationDuration: `${STEP_MS}ms` }} />
            </span>
          ))}
        </div>
        <span className="shrink-0 text-[12.5px] text-steel tabular-nums">Step {step + 1} of {count}</span>
      </div>
    </div>
  );
}
