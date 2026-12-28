"use client";

import { ChevronDown, CirclePlay } from "lucide-react";
import { lazy, Suspense, useState } from "react";
import type { GuideId } from "@/lib/guides";
import { cn } from "@/lib/utils";

const FeatureDemo = lazy(() => import("./demo/FeatureDemo").then((m) => ({ default: m.FeatureDemo })));

/** A short walkthrough of the page you are on. Closed until asked for, so it never gets in the way. */
export function PageGuide({ id }: { id: GuideId }) {
  const [open, setOpen] = useState(false);
  return (
    <section aria-label="How this page works" className="mb-6">
      <button type="button" onClick={() => setOpen(!open)} aria-expanded={open} className="inline-flex min-h-10 items-center gap-2 rounded-lg border border-line-strong bg-surface px-3.5 text-[14px] font-medium hover:bg-neutral-soft">
        <CirclePlay className="size-4 text-accent" aria-hidden /> {open ? "Hide the walkthrough" : "Watch how this page works"}
        <ChevronDown className={cn("size-4 text-steel transition-transform", open && "rotate-180")} aria-hidden />
      </button>
      {open && <div className="mt-3 rounded-xl border border-line bg-surface p-4 sm:p-6"><Suspense fallback={<div className="skeleton h-72 rounded-lg" />}><FeatureDemo id={id} /></Suspense></div>}
    </section>
  );
}
