"use client";

import { ArrowLeft, ArrowUp } from "lucide-react";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { cn } from "@/lib/utils";

/** Back (previous page) on the left, back-to-top on the right. Glass, because they float over content. */
export function FloatingControls() {
  const pathname = usePathname();
  const router = useRouter();
  const [showTop, setShowTop] = useState(false);

  useEffect(() => {
    const onScroll = () => setShowTop(window.scrollY > 480);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, [pathname]);

  const inApp = pathname !== "/" && !["/login", "/signup"].includes(pathname);
  const showBack = pathname !== "/";
  // In the app the sidebar owns the left edge on large screens; start the back button after it.
  // On the sign-in pages the left half holds text, so start it in the right half.
  const backX = inApp ? "left-4 sm:left-6 lg:left-[17rem]" : "left-4 sm:left-6 lg:left-[calc(51.2%+1.5rem)]";

  function goBack() {
    if (window.history.length > 1) router.back();
    else router.push(inApp ? "/dashboard" : "/");
  }

  const btn = "glass-chip fixed bottom-5 z-40 grid size-11 place-items-center rounded-full text-ink transition-colors hover:text-accent sm:bottom-6";
  return (
    <>
      {showBack && (
        <button onClick={goBack} aria-label="Go back to the previous page" className={cn(btn, backX)}>
          <ArrowLeft className="size-5" />
        </button>
      )}
      {showTop && (
        <button onClick={() => window.scrollTo({ top: 0, behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" })} aria-label="Back to top" className={cn(btn, "right-4 sm:right-6")}>
          <ArrowUp className="size-5" />
        </button>
      )}
    </>
  );
}
